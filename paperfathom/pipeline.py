"""Bounded samples with per-source audit and immutable run folders."""
import hashlib
import os
import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .catalog import connect, consolidate
from .classifier import ROOT, classify, discovery, load_rules, news_category
from .collector import Client, collect
from .tracker import remember, pending

# Anchor on literal separators so a large, clean page does not need a
# case-insensitive match attempt at every character. The diagnostic line
# is unchanged since none of the path prefixes can span lines.
DRIVE = re.compile(
    r":(?:(?<=(?<!\w)(?i:[a-z]):)|(?<=(?i:file):))[\\/]"
    r"|/(?<![:/\w]/)(?i:home|root|Users|tmp|private|var|opt|mnt|usr|etc)/"
    r"|\\\\(?<!\\\\\\)[\w.-]+\\[\w.-]"
)
SECRET = re.compile(r"(?i)-----BEGIN (?:\w+ )?PRIVATE KEY|(?:gh[pousr]_|github_pat_|sk-)[a-z0-9_-]{20,}|(?:api[_-]?key|password|authorization|access_token)[\"']?\s*[:=]\s*[\"']?[a-z0-9_+./=-]{8,}")
IGNORE = {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules", "build", "dist"}


# Each alternative of SECRET starts with one of these literal prefixes.
_SECRET_STARTS = ("-----", "gh", "github_", "sk-", "api", "password", "authorization", "access_token")
_OVERLAP = max(map(len, _SECRET_STARTS)) - 1


def _credential(text):
    """Index candidate starts, then check the original, unsliced input."""
    if len(text) < 128:
        return SECRET.search(text)
    step = 65536
    for start in range(0, len(text), step):
        part = text[start:start + step + _OVERLAP]
        # Match the additional letters accepted by Python's re.I for ASCII
        # ranges. Preserve the offset of every character in the original.
        if not part.isascii():
            part = part.replace("İ", "I").replace("ı", "i").replace("ſ", "s").replace("K", "k")
        lower = part.lower()
        if len(lower) != len(part):
            return SECRET.search(text)
        for prefix in _SECRET_STARTS:
            pos = lower.find(prefix)
            while 0 <= pos < step:
                if SECRET.match(text, start + pos):
                    return SECRET.search(text)  # Earliest diagnostic across all alternatives.
                pos = lower.find(prefix, pos + 1)
    return None


def inspect_text(text):
    for search, tag in ((DRIVE.search, "local-path"), (_credential, "credential")):
        match = search(text)
        if match:
            raise ValueError(f"{tag} line {text.count(chr(10), 0, match.start())+1}")


def inspect_file(name, data):
    if re.fullmatch(r"data/private/v\d+/[a-f0-9]{40}\.zip",name):
        import io
        from zipfile import ZipFile
        with ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist())>250_000_000:
                raise ValueError("oversized backup")
            for item in z.infolist():
                key=item.filename
                if "\\" in key or ".." in key.split("/") or key.startswith("/") or key.endswith(".zip"):
                    raise ValueError("invalid backup entry")
                inspect_text(key)
                if not item.is_dir():
                    inspect_file(key,z.read(item))
        return
    if name.endswith(".png") and (name in {"web/share.png","site/share.png"} or name.startswith(("data/screens/", "data/live/", "web/previews/"))):
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("unexpected screenshot")
        pos = 8
        while pos < len(data):
            size = int.from_bytes(data[pos:pos+4],"big")
            if data[pos+4:pos+8] not in {b"IHDR",b"IDAT",b"IEND",b"sRGB",b"gAMA",b"cHRM"}:
                raise ValueError("image metadata")
            pos += size+12
        if pos != len(data) or data[-8:-4] != b"IEND":
            raise ValueError("invalid PNG")
        return
    inspect_text(data.decode("utf8"))


def _inspect_cell(value):
    """Scan decoded JSON fields so escaped math next to Unicode is not a network path."""
    if "\\" not in value or not value.lstrip().startswith(("{", "[", '"')):
        return inspect_text(value)

    def unique(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError("duplicate database key")
        return data

    try:
        data = json.loads(value, object_pairs_hook=unique)
    except json.JSONDecodeError:
        return inspect_text(value)
    # Check credential assignments spanning a key and its value, including
    # escaped keys. A filesystem path must be present in the decoded text.
    if _credential(value) or _credential(json.dumps(data, ensure_ascii=False)):
        raise ValueError("credential in database cell")
    pending = [data]
    while pending:
        part = pending.pop()
        if isinstance(part, str):
            inspect_text(part)
        elif isinstance(part, dict):
            pending.extend(part.keys())
            pending.extend(part.values())
        elif isinstance(part, list):
            pending.extend(part)


def scan_database(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",) or db.execute(
                "PRAGMA foreign_key_check").fetchone():
            raise ValueError("database integrity")
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            for row in db.execute('SELECT * FROM "' + table.replace('"', '""') + '"'):
                for value in row:
                    if isinstance(value, str):
                        _inspect_cell(value)


def snapshot(root=ROOT):
    """Use SQLite's online backup API and rehearse a restore in a fresh directory."""
    source = root / "data" / "paperfathom.sqlite3"
    if not source.is_file():
        raise ValueError("no catalog")
    dest = source.parent / "snapshots" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    dest.mkdir(parents=True)
    target = dest / source.name
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True)) as original, \
            closing(sqlite3.connect(target)) as copy:
        original.backup(copy)
        count = copy.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
    checksum = hashlib.sha256(target.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as temp:
        restored = Path(temp) / target.name
        shutil.copyfile(target, restored)
        scan_database(restored)
        with closing(sqlite3.connect(restored)) as check:
            if check.execute("SELECT COUNT(*) FROM entries").fetchone()[0] != count or \
                    hashlib.sha256(restored.read_bytes()).hexdigest() != checksum:
                raise ValueError("restore mismatch")
    (dest / "SHA256SUMS").write_bytes(f"{checksum}  {target.name}\n".encode())
    return dest.relative_to(root).as_posix(), count


def recover(batch, root=ROOT):
    """Recover to a separate destination. Never replace an existing database."""
    if not re.fullmatch(r"[0-9]{8}T[0-9]{12}Z", batch):
        raise ValueError("snapshot id")
    source = root/"data"/"snapshots"/batch
    verify_manifest(source/"SHA256SUMS")
    target = root/"data"/"recovery"/batch
    target.mkdir(parents=True,exist_ok=False)
    name = "paperfathom.sqlite3"
    shutil.copyfile(source/name,target/name)
    scan_database(target/name)
    if hashlib.sha256((source/name).read_bytes()).digest()!=hashlib.sha256((target/name).read_bytes()).digest():
        raise ValueError("recovery checksum")
    return (target/name).relative_to(root).as_posix()


def verify_manifest(path):
    names = set()
    for line in path.read_text("utf-8").splitlines():
        expected, name = line.split("  ", 1)
        if name not in {"papers.json","news.json","status.json","report.md","paperfathom.sqlite3"}:
            raise ValueError("unexpected artifact")
        if expected != hashlib.sha256((path.parent / name).read_bytes()).hexdigest():
            raise ValueError("checksum")
        names.add(name)
    if names == {"paperfathom.sqlite3"}:
        return
    if names != {"papers.json","news.json","status.json","report.md"}:
        raise ValueError("missing artifacts")
    def read(filename):
        return json.loads((path.parent / filename).read_text("utf-8"))
    meta = read("status.json")
    papers = read("papers.json")
    if meta.get("batch", path.parent.name) != path.parent.name:
        raise ValueError("batch identity")
    for source, health in meta["health"].items():
        scans = [a for a in meta["audits"] if a["source"] == source]
        if (health["statuses"] != Counter(a["status"] for a in scans)
                or health["returned"] != sum(a["returned"] for a in scans)
                or health["kept"] != sum(a["kept"] for a in scans)
                or health["requests"] != sum(len(a["calls"]) for a in scans)):
            raise ValueError("health totals")
    for kind, rows in (("paper", papers), ("news", read("news.json"))):
        totals = meta["totals"][kind]
        if not (len({x["id"] for x in rows}) == len(rows) == totals["unique"]
                == totals["kept"] - totals["merged"] - totals["isolated"]):
            raise ValueError("identity totals")
        for row in rows:
            if not row["observations"] or not all(
                    meta["audits"][o["audit"]]["source"] == o["source"] for o in row["observations"]):
                raise ValueError("provenance")
    for t in meta["topics"]:
        ids = {x["id"] for x in papers if t["topic"] in x["matched_topics"]}
        if (len(ids) != t["unique"] or not set(t["examples"]) <= ids
                or t["kept"] != sum(c["kept"] for c in t["counts"])
                or t["returned"] != sum(c["returned"] for c in t["counts"])
                or not t["unique"] <= t["kept"] <= t["returned"]):
            raise ValueError("topic counts")


def verify(root=ROOT, staged=False):
    load_rules(root)
    count = 0
    if staged:
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.DEVNULL)
        paths = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0")
        for path in filter(None, paths):
            if path.split("/")[0] in IGNORE | {"data", ".runtime", "site"}:
                raise ValueError("private staged file")
            inspect_file(path, git("show", ":" + path))
            count += 1
        return count
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            if path.is_symlink():
                raise ValueError("symlink")
            if path.is_dir():
                if path.name not in IGNORE:
                    if (path.parent in (root / "data" / "runs", root / "data" / "snapshots")
                            and not (path / "SHA256SUMS").is_file()):
                        raise ValueError("missing batch manifest")
                    pending.append(path)
                continue
            try:
                if path.name == "SHA256SUMS":
                    verify_manifest(path)
                if path.suffix in {".sqlite", ".sqlite3", ".db"}:
                    scan_database(path)
                else:
                    inspect_file(path.relative_to(root).as_posix(),path.read_bytes())
            except ValueError as exc:
                raise ValueError(path.relative_to(root).as_posix() + " " + str(exc)) from None
            count += 1
    return count


def target_windows(rules,end):
    policy=rules["sources"]
    config=policy["targeted"]
    watch=rules["watchlist"]
    n=end.toordinal()
    from .serials import directory
    journals=list(directory(watch)["journals"])
    # Break ties in the original rotating order. Prioritize the oldest observed
    # coverage and leave unfinished slices to the fair resumption lanes.
    order=journals[n%len(journals):]+journals[:n%len(journals)]
    last=policy.get("last_ok",{})
    backlog=policy.get("catchup",{})
    key=lambda journal:("crossref","target/"+journal)
    order.sort(key=lambda j:last.get(key(j)) or "")
    year=end.year if end.month>=10 else end.year-1
    venue=config["venues"][n%len(config["venues"])]
    full=next(r[1] for r in watch["conference_identity"] if r[0]==venue)
    label=f"target/{venue}/{year}"
    result=[]
    span=timedelta(days=config["window"]-1)
    for journal in order:
        stop=last.get(key(journal))
        if backlog.get(key(journal)) or stop and stop>=str(end):
            continue
        # A missed rotation must not drop the days before the current window.
        left=min(end-span,date.fromisoformat(stop)+timedelta(days=1)) if stop else end-span
        result.append(("target/"+journal,"ISSN "+watch["issn"][journal][0],left,min(end,left+span)))
        if len(result)>=config.get("journals_per_run",1):
            break
    if not policy.get("last_ok",{}).get(("crossref",label)) or policy.get("catchup",{}).get(("crossref",label)):
        result.append((label,"CONF "+full,date(year,1,1),min(end,date(year,12,31))))
    # Rotating three-year history, separate from the latest 30 days.
    prior_year=year-1-(n//len(journals))%2
    old=journals[(n+1)%len(journals)]
    old_label="target/"+old+"/"+str(prior_year)
    if not policy.get("last_ok",{}).get(("crossref",old_label)) or policy.get("catchup",{}).get(("crossref",old_label)):
        result.append((old_label,"ISSN "+watch["issn"][old][0],date(prior_year,1,1),date(prior_year,12,31)))
    return result[:config["per_run"]]


def by_source(args):
    name, policy, queries, end, days = args
    if policy.get("incremental"):
        size = policy["sources"][name].get("batch_size",policy["page_size"])
        policy = dict(policy,page_size=size)
        if name=="crossref" and not policy.get("supplement"):
            policy.update(request_budget=64,time_budget=480)
    client = Client(policy)
    kind = policy["sources"][name]["kind"]
    if policy.get("supplement",{}).get(name) in ("retry","fresh"):
        from .health import resume
        return resume(client,name,policy,queries,end)
    if name == "hf":
        # The service's current calendar day can lag UTC. Each day has its own checkpoint.
        dates = [end-timedelta(days=i) for i in range(policy["daily_days"])]
        from .health import listing_ranges
        held=policy.get("delayed_listings",[])
        result = [(None, *collect(client, name, d, d)) for d in dates if listing_ranges(d,d,held)]
        stop=policy.get("last_ok",{}).get((name,""))
        if stop and date.fromisoformat(stop)<dates[-1]-timedelta(days=1):
            # The API is per-day. An interrupted older interval stays in the queue.
            left=date.fromisoformat(stop)+timedelta(days=1)
            for lo,hi in listing_ranges(left,dates[-1]-timedelta(days=1),held):
                result.append((None,*collect(client,name,lo,hi)))
        for left,right,offset in policy.get("catchup",{}).get((name,""),[])[:3]:
            d = date.fromisoformat(left)
            if not listing_ranges(d,d,held):
                continue
            if d not in dates or (offset and next(a for _,_,a in result if a["start"] == left)["limited"]):
                for lo,hi in listing_ranges(d,date.fromisoformat(right),held):
                    page=offset if str(lo)==left and str(hi)==right else 0
                    result.append((None,*collect(client,name,lo,hi,None,page,True)))
        return result
    if kind == "news":
        width = policy["sources"][name].get("window",policy["feed_days"])
        return [(None, *collect(client, name, end-timedelta(days=width-1), end))]
    if policy.get("targets_only") and name=="pubmed":
        queries=[]
    if policy.get("targets_only") and name=="crossref":
        # Keep the history budget separate from current venue queries.
        pending=[(label,q,w) for label,q,*_ in queries for w in policy.get("catchup",{}).get((name,label),[])]
        queued=sorted(pending,key=lambda x:(x[2][0],x[2][2],x[0]))[:4]
        queries=[]
    else:
        queued=[]
    from .tracker import compact
    result = []
    previous = policy.get("last_ok",{})
    # Weekly sweep per topic, otherwise refresh from the last attempted date with one day overlap.
    for index,(label,query,*_) in enumerate(queries):
        left = end-timedelta(days=days-1)
        stop = previous.get((name,label))
        if stop and days==7:
            overlap=min(end,date.fromisoformat(stop)-timedelta(days=1))
            weekly=(end.toordinal()+index)%7==0
            left=min(left,overlap) if weekly else overlap
            # A submission can become public several days after its datestamp.
            # Include one already-aged week in the rotating arXiv topic pass.
            if weekly and name=="arxiv" and policy.get("primary_sweep"):
                left=min(left,end-timedelta(days=13))
        result.append((label,*collect(client,name,left,end,query)))
    if name=="pubmed" and policy.get("clinical"):
        label,query=policy["clinical"]
        window=policy.get("catchup",{}).get((name,label),[])
        l,r,n=window[0] if window else (str(end-timedelta(days=29)),str(end),0)
        result.append((label,*collect(client,name,date.fromisoformat(l),date.fromisoformat(r),query,n,bool(window))))
    if name=="crossref" and policy.get("incremental") and (policy.get("targets") or queued):
        # Targeted checks share one bounded budget, separate from keyword search.
        special=Client(dict(policy,pages=3,page_size=policy["targeted"]["page"],request_budget=15,time_budget=160))
        special.next_time=client.next_time
        special.blocked=client.blocked
        for label, query, left, right in policy.get("targets",[]):
            queue=policy.get("catchup",{}).get((name,label),[])
            if queue:
                l,r,offset=queue[0]
                result.append((label,*collect(special,name,date.fromisoformat(l),date.fromisoformat(r),query,offset,True)))
            else:
                result.append((label,*collect(special,name,left,right,query)))
    for label,q,(left,right,offset) in queued:
        if name in special.blocked:
            break
        result.append((label,*collect(special,name,date.fromisoformat(left),date.fromisoformat(right),q,offset,True)))
    if name=="arxiv" and policy.get("incremental") and name not in client.blocked:
        # Only use spare capacity. Finish the active category window before opening another.
        key="category/cs.CV"
        gaps={label:w for (src,label),w in policy.get("catchup",{}).items() if src==name and w}
        if key in gaps:
            l,r,n=gaps[key][0]
            result.append((key,*collect(client,name,date.fromisoformat(l),date.fromisoformat(r),key,n,True)))
        elif not gaps and all(a["status"]=="ok" and not a["limited"] for _,_,a in result):
            latest=end-timedelta(days=1)
            last=previous.get((name,key))
            day=date.fromisoformat(last)+timedelta(days=1) if last else latest
            # Start with the oldest missed date. Revisit observations made before
            # the UTC submission day closed, without jumping over pending pages.
            early=sorted(d for d in policy.get("early_category_days",()) if d<=latest)
            # Alternate the oldest missing dates and the oldest due rechecks.
            # Share the client quota and add one slot only when both queues need it.
            for i in range(policy["daily_days"]+int(bool(early) and day<=latest)):
                if day<=latest and (not early or i%2==0):
                    current=day
                    day+=timedelta(days=1)
                elif early:
                    current=early.pop(0)
                else:
                    break
                if name in client.blocked or len(client.calls)>=policy["request_budget"]:
                    break
                rows,audit=collect(client,name,current,current,key)
                result.append((key,rows,audit))
                if audit["status"]!="ok" or audit["limited"]:
                    break
    historical = []
    for label, query, *_ in queries:
        gaps = compact(policy.get("catchup", {}).get((name, label),[]))
        scan = next(a for topic,_,a in result if topic == label)
        available = [w for w in gaps if not (scan["status"]=="ok" and not scan["limited"]
                     and scan["start"] <= w[0] <= w[1] <= scan["end"])]
        for rank,window in enumerate(available):
            historical.append((rank,label,query,window))
    for rank,label,query,(left,right,offset) in sorted(historical)[:policy.get("catchup_budget",15)]:
        if name in client.blocked:
            break
        result.append((label, *collect(client,name,date.fromisoformat(left),
                                      date.fromisoformat(right),query,offset,True)))
    return result


def screen(groups, rules):
    audits, selected, mentions = [], [], Counter()
    for label, items, audit in groups:
        index = len(audits)
        audit.update(topic=label, kept=0, rejected=Counter())
        audits.append(audit)
        venues={}
        for item in items:
            if label in ("target/AAAI/2025","target/AAAI/2026"):
                from .quality import aaai_issue
                if (aaai_issue(item) not in ("main","special")
                        or not str(item.get("published_at") or item.get("date") or "").startswith(label[-4:])):
                    audit["rejected"]["unverified_track"]+=1
                    continue
            if (label or "").startswith("target/") and item.get("type")=="proceedings-article":
                # The same identity check would reject this entire unrelated container.
                from .quality import identify
                signature=(item.get("venue"),tuple(item.get("issn") or ()))
                if signature not in venues:
                    candidate=dict(item,status="published")
                    identify(candidate,rules["watchlist"])
                    venues[signature]=candidate.get("venue_code")==label.split("/")[1]
                if not venues[signature]:
                    audit["rejected"]["other_container"]+=1
                    continue
            # Reject unsafe upstream records before they can reach a dump, DB or public log.
            try:
                inspect_text(json.dumps(item,ensure_ascii=False))
            except ValueError:
                audit["rejected"]["unsafe_metadata"] += 1
                continue
            labels = classify(item, rules)
            if not labels:
                audit["rejected"]["excluded"] += 1
                continue
            if item.get("kind") == "news":
                cat = news_category(item, rules)
                outlet = rules["sources"]["sources"].get(item["source"],{})
                if outlet.get("market"):
                    from .markets import admit
                    from .publisher import link
                    if not link(item["url"]) or not admit(item["title"],item["source"]):
                        audit["rejected"]["market_filter"] += 1
                        continue
                    cat = "财经市场"
                elif outlet.get("editorial"):
                    from .pulse import industry
                    from .publisher import link
                    cat = industry(item["title"], item["source"], outlet["editorial"]=="media", outlet.get("release"))
                    if not cat or not link(item["url"]):
                        audit["rejected"]["out_of_scope"] += 1
                        continue
                    # Feed summaries stay in the local evidence store, outside the public projection.
                elif item["source"] in rules["sources"].get("daily_feeds",{}) or item["source"]=="mit":
                    title = item["title"].lower()
                    signal = re.search(r"image|vision|video|multimodal|world model|robot|satellite|"
                                       r"earth observation|weather model|eye screening|medgemma|"
                                       r"flood forecasting|open model|decision model|climate risk|gemini live|spatial reasoning|3d reconstruction|diffusion model",title)
                    if not signal:
                        audit["rejected"]["out_of_scope"] += 1
                        continue
                    cat = ("地球观测动态" if item["source"] == "nasa" else
                           "医学人工智能" if re.search("medgemma|eye screening", title) else cat or "研究进展")
                if not cat and not labels["directions"]:
                    audit["rejected"]["out_of_scope"] += 1
                    continue
                item.update(category=cat or "专题动态", source_status=audit["status"])
                matches = [None]
            elif item.get("type") and not (item["type"]=="book-chapter" and (label or "").startswith("target/")) and item["type"] not in {"journal-article", "proceedings-article",
                                                           "posted-content", "report"}:
                audit["rejected"]["publication_type"] += 1
                continue
            else:
                if label=="category/cs.CV":
                    matches=labels["queries"][:1] or ([label] if discovery(item,rules) else [])
                elif label and label.startswith("target/"):
                    from .quality import identify
                    copy=dict(item,status="published")
                    identify(copy,rules["watchlist"])
                    matches=(labels["queries"][:1] or ([label] if discovery(item,rules) else [])) if copy.get("venue_code")==label.split("/")[1] else []
                else:
                    matches = [q for q in labels["queries"] if not label or q == label]
                if not matches:
                    audit["rejected"]["no_match"] += 1
                    continue
            audit["kept"] += 1
            for query in matches:
                mentions[index, query] += 1
                selected.append((item, query, index))
    return audits, selected, mentions


def summarize(rules, audits, papers, news, conflicts, mentions):
    topics, totals = [], {}
    for label, *_ in rules["keywords"]["queries"]:
        counts = [dict(audit=i, returned=a["returned"], kept=mentions[i, label])
                  for i, a in enumerate(audits) if a["topic"] == label or a["source"] == "hf"
                  or (a["topic"] or "").startswith("target/") and mentions[i,label]]
        matching = [row for row in papers if label in row["matched_topics"]]
        matching.sort(key=lambda row: (row["evidence"], row.get("first_public_at")
                                      or row.get("published_at") or ""), reverse=True)
        topics.append(dict(topic=label, counts=counts, returned=sum(x["returned"] for x in counts),
                           kept=sum(x["kept"] for x in counts), unique=len(matching),
                           examples=[x["id"] for x in matching[:2]]))
    for name, items in (("paper", papers), ("news", news)):
        group = [a for a in audits if rules["sources"]["sources"][a["source"]]["kind"] == name]
        kept = sum(a["kept"] for a in group)
        isolated = len({(c["audit"], c["url"]) for c in conflicts if audits[c["audit"]] in group})
        totals[name] = dict(returned=sum(a["returned"] for a in group), kept=kept, unique=len(items),
                            isolated=isolated, merged=kept-len(items)-isolated,
                            directions=Counter(k for x in items for k in x["directions"]),
                            domains=Counter(k for x in items for k in x["domains"]))
    totals["categories"] = Counter(x["category"] for x in news)
    totals["evidence"] = Counter(x["evidence"] for x in papers)
    return topics, totals


def escape(title):
    return re.sub(r"([\\\[\]<>*\x60_])", r"\\\1", title)


def report(meta, papers, news, rules):
    audits, stats = meta["audits"], meta["totals"]
    by_id = {p["id"]: p for p in papers}
    lines = ["# PaperFathom · 公开元数据检索", "", f'{meta["version"]} · {meta["collected_at"]} · UTC',
             "", "按主题有界抽样。arXiv 用提交日期，Crossref 和 PubMed 用出版日期。"
             "HF 按上榜日共享一次候选池，各主题在本地单独初筛，不能将各行相加。"
             "新闻只覆盖订阅源当前给出的日期窗口。未做全文核验、学术打分或人工准确率评估。",
             "", "## 收录核对", ""]
    for name, label in (("paper", "论文"), ("news", "新闻")):
        s = stats[name]
        lines.append(f'- {label}返回 {s["returned"]}，保留 {s["kept"]}，合并 {s["merged"]}，'
                     f'隔离 {s["isolated"]}，唯一 {s["unique"]}。')
        for key, axis in (("directions", "A"), ("domains", "B")):
            values = rules["taxonomy"]["dimensions"][axis]["values"]
            lines.append("  - " + (" · ".join(f"{values[k]} {n}" for k, n in s[key].items()) or "无标签"))
    lines += ["", "## 检索主题", ""]
    for topic in meta["topics"]:
        lines += [f'### {topic["topic"]}', "",
                  f'返回 {topic["returned"]}，主题匹配 {topic["kept"]}，去重后 {topic["unique"]}。', "",
                  "|来源|检索条件与日期|返回|匹配|状态与异常|", "|---|---|---:|---:|---|"]
        for row in topic["counts"]:
            a = audits[row["audit"]]
            label = a["query"] or "每日列表本地匹配"
            notes = " ".join([a["status"], "抽样截断" if a["limited"] else "", *a["warnings"]])
            lines.append(f'|{a["source"]}|{label} · {a["start"]} 至 {a["end"]}|'
                         f'{row["returned"]}|{row["kept"]}|{notes}|')
        lines.append("")
        for key in topic["examples"]:
            p = by_id[key]
            lines.append(f'- [{escape(p["title"])}](<{p["url"]}>) · {p["evidence"]} · {key}')
        if not topic["examples"]:
            lines.append("本批无符合条件的条目。")
        lines.append("")
    lines.extend(["## 科研新闻", ""])
    for row in news:
        # Restored records keep a source list. Reporting must not mutate provenance.
        attribution=row.get("source") or " · ".join(row["sources"])
        lines.append(f'- {row["published_at"][:10]} · {attribution} · {row["category"]} · '
                     f'[{escape(row["title"])}](<{row["url"]}>)')
    lines.extend(["", "## 来源审计", "", "完整请求、时间字段、截断、错误和分类计数见 [运行记录](status.json)。"])
    for key in meta["health"]:
        lines.append(f'- {key} · {meta["health"][key]}')
    return "\n".join(lines) + "\n"


def write_batch(path, objects):
    path.mkdir()
    lines = []
    for name, obj in objects.items():
        text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
        inspect_text(text)
        data = text.encode()
        (path / name).write_bytes(data)
        lines.append(hashlib.sha256(data).hexdigest() + "  " + name)
    (path / "SHA256SUMS").write_bytes(("\n".join(lines) + "\n").encode())


def isolated_failure(health, prior):
    """An unsuccessful retry may report diagnostics against an intact prior archive."""
    return bool(health and set(health)<set(prior) and
                all(h.get("continuation") for h in health.values()) and
                any(h.get("statuses",{}).get("ok") for k,h in prior.items() if k not in health))


def category_rechecks(prior,last,today):
    """Revisit recent submissions after the UTC boundary, moderation and weekends."""
    due=set()
    for row in prior.get("receipts",[]):
        if (row.get("topic")!="category/cs.CV" or not row.get("at") or not last
                or row["start"]!=row["end"] or row["end"]>last):
            continue
        day=date.fromisoformat(row["end"])
        observed=datetime.fromisoformat(row["at"].replace("Z","+00:00")).astimezone(timezone.utc).date()
        # A later observation satisfies every earlier milestone for the same day.
        if any(observed<day+timedelta(days=n)<=today for n in (1,4,7)):
            due.add(day)
    return due


def defer_papers(policy,db,now):
    """Respect server backoff on a new daily run, including a manually requested venue scan."""
    pending={k for k,spec in policy["sources"].items() if spec["kind"]=="paper"}
    for raw, in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
        if not pending:
            break
        states=json.loads(raw)
        for key in pending.intersection(states):
            prior=states[key]
            # A supplemental metadata endpoint has its own request budget.
            # It cannot suspend collection of DOI records or mark a date covered.
            if key=="crossref" and prior.get("index_check"):
                policy["index_check"]=prior["index_check"]
            if key=="arxiv":
                today=now.astimezone(timezone.utc).date()
                last=policy.get("last_ok",{}).get((key,"category/cs.CV"))
                policy["early_category_days"]=category_rechecks(prior,last,today)
            if key=="hf":
                policy["delayed_listings"]=[q["window"] for q in prior.get("queue",[])
                    if q.get("reason")=="listing_delay" and q.get("retry")
                    and now<datetime.fromisoformat(q["retry"])]
            pending.remove(key)
            retry=prior.get("next_retry")
            blocked=prior.get("retry_after") or set(prior.get("errors",{})) & {
                "throttled","denied","upstream","timeout","network"}
            if blocked and retry and now<datetime.fromisoformat(retry):
                del policy["sources"][key]


def run(root=ROOT, end=None, days=None, pages=None, fetch=by_source, daily=False, news_only=False, paper_only=False, targets_only=False, supplement=None):
    rules = load_rules(root)
    policy = rules["sources"]
    if daily or news_only:
        policy["incremental"] = True
        # Only the main collection gets wider first passes. Keep delta and venue work separate.
        policy["primary_sweep"] = daily and not (news_only or paper_only or supplement or targets_only)
        policy["page_size"] = policy["daily_page_size"]
        for spec in policy["sources"].values():
            spec["retries"] = spec.get("daily_retries",policy["retries"])
        policy["sources"].update(policy.get("daily_feeds",{}))
    if daily or news_only:
        policy["sources"].update(policy.get("extensions",{}))
    if news_only:
        policy["sources"] = {k:v for k,v in policy["sources"].items() if v["kind"]=="news"}
    if paper_only:
        policy["sources"] = {k:v for k,v in policy["sources"].items() if v["kind"]=="paper"}
    if pages is not None:
        policy["pages"] = pages
    now = datetime.now(timezone.utc)
    from .digest import CN
    calendar = now.astimezone(CN).date() if daily else now.date()
    end = end or calendar
    days = days if days is not None else policy["window_days"]
    if not 1 <= days <= 3650 or not 1 <= policy["pages"] <= 10 or end > calendar:
        raise ValueError("date or page range")
    folder = root / "data"
    dest = folder / "runs" / now.strftime("%Y%m%dT%H%M%S%fZ")
    dest.parent.mkdir(parents=True, exist_ok=True)
    path = folder / "paperfathom.sqlite3"
    if path.exists():
        with closing(sqlite3.connect(path)) as old:
            if old.execute("PRAGMA user_version").fetchone()[0] < 2:
                snapshot(root)
        if days == 7 or supplement:
            with closing(connect(path)) as current:
                policy["catchup"] = pending(current)
                policy["last_ok"] = {(s,t):d for s,t,d in current.execute("SELECT source,topic,last_ok FROM checkpoints")}
    if supplement:
        from .health import due
        with closing(connect(path)) as db:
            history = {}
            for h, in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
                for k,v in json.loads(h).items():
                    history.setdefault(k,v)
        plan = due(history,now,supplement=="retry")
        if "crossref" in plan:
            policy.update(request_budget=84,time_budget=640,catchup_budget=36)
        print("Checkpoint plan",plan)
        if not plan:
            return None,None
        watch=rules["watchlist"]
        policy.update(history=history,include_delta=supplement=="delta",supplement=plan,venue_queries={
            **{k:"ISSN "+v[0] for k,v in watch["issn"].items()},
            **{x[0]:"CONF "+x[1] for x in watch["conference_identity"]}})
        policy["sources"]={k:policy["sources"][k] for k in plan}
    if targets_only:
        policy["sources"]={k:policy["sources"][k] for k in ("crossref","pubmed")}
        policy.update(targets_only=True,incremental=True)
    if (daily or targets_only) and not news_only:
        policy["targets"]=target_windows(rules,end)
        medical=[k for k in ("TMI","MedIA","JBHI","Radiology","Medical Physics") if k in rules["watchlist"]["issn"]]
        name=medical[end.toordinal()%len(medical)]
        policy["clinical"]=("target/"+name,"ISSN "+rules["watchlist"]["issn"][name][0])
    if not news_only and path.exists() and not supplement:
        with closing(connect(path)) as db:
            defer_papers(policy,db,now)
    from .collector import prepare_feeds, feed_health, material_checks, material_blocked, release_batches
    if not news_only:
        checks=material_checks(folder)
        for host in ("crossref","epmc","arxiv"):
            if material_blocked(checks,host,now=now):
                policy["sources"].pop(host,None)
    if daily or news_only:
        light=os.getenv("PF_NEWS_LIGHT")=="1"
        mode=os.getenv("PF_NEWS_MODE") or ("live" if light else "incremental")
        if mode not in ("live","incremental","backfill","recovery"):
            raise ValueError("unknown news mode")
        policy["planned"]=sum(spec["kind"]=="news" and spec.get("enabled",True) and
                              (not light or spec.get("priority",2)==1) for spec in policy["sources"].values())
        policy["news_mode"]=mode
        with closing(connect(path)) as old:
            prepare_feeds(policy,old,now,light=light)
    if not policy["sources"]:
        return None,None
    config = [(k, policy, rules["keywords"]["queries"], end, days) for k in policy["sources"]]
    with ThreadPoolExecutor(max_workers=min(6, len(config))) as pool:
        # Keep release feeds on the same GitHub host sequential.
        direct=[job for job in config if not policy["sources"][job[0]].get("release")
                and policy["sources"][job[0]].get("adapter")!="hkfinance"]
        groups = [g for group in pool.map(fetch, direct) for g in group]
        fiscal=False
        for job in config:
            spec=policy["sources"][job[0]]
            if spec.get("adapter")=="hkfinance":
                if fiscal:
                    import time
                    time.sleep(spec["delay"])
                fiscal=True
                groups.extend(fetch(job))
        groups.extend(release_batches(config, fetch))
    if not groups:
        return None,None
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    audits, selected, mentions = screen(groups, rules)
    index_check=None
    if policy.get("targets") and "crossref" in policy["sources"]:
        from .collector import abstract_index
        index_check=abstract_index([x for x,_,idx in selected if (audits[idx].get("topic") or "").startswith("target/")],
                                   policy.get("index_check"))
    with closing(connect(folder / "paperfathom.sqlite3")) as db, db:
        db.execute("BEGIN IMMEDIATE")
        all_rows, conflicts = consolidate(db, selected, stamp, rules, dest.name)
        papers = [x for x in all_rows if x["kind"] == "paper"]
        news = [x for x in all_rows if x["kind"] == "news"]
        topics, totals = summarize(rules, audits, papers, news, conflicts, mentions)
        health = {}
        from .tracker import diagnostics
        for source in policy["sources"]:
            scans = [x for x in audits if x["source"] == source]
            if not scans:
                continue
            health[source] = dict(continuation=bool(supplement or news_only),started_at=now.isoformat(timespec="seconds"),**diagnostics(db,source,scans,stamp,dest.name),statuses=Counter(x["status"] for x in scans),
                                  returned=sum(x["returned"] for x in scans),
                                  kept=sum(x["kept"] for x in scans),
                                  requests=sum(len(x["calls"]) for x in scans),
                                  warning_counts=Counter(w for x in scans for w in x.get("warnings",[])
                                                        if w in ("short page","missing title or link","unknown publication date")),
                                  quarantined=sum(x["rejected"].get("unsafe_metadata",0) for x in scans))
            state=health[source]
            if source=="crossref" and index_check:
                state["index_check"]=index_check
            feed_health(policy,source,scans,stamp,state)
            if policy["sources"][source]["kind"]=="news":
                state.update(planned=policy.get("planned"),ingestion_mode=policy.get("news_mode","incremental"),
                             backfilled=sum(r["first_seen_at"]==stamp and r.get("backfill",False)
                                            and r["id"] in state["identified"] for r in news))
            elif daily and not supplement and not targets_only and state["statuses"].get("ok"):
                state["primary_at"]=stamp
        meta = dict(version=(root / "VERSION").read_text().strip(), schema=1, collected_at=stamp,
                    started_at=now.isoformat(timespec="seconds"), batch=dest.name,
                    rule_versions={k: v["version"] for k,v in rules.items()},
                    health=health, audits=audits, totals=totals, topics=topics, conflicts=conflicts)
        remember(db, meta)
        meta["gaps"] = sum(map(len, pending(db).values()))
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            stage = Path(temp) / "report"
            write_batch(stage, {"papers.json": papers, "news.json": news, "status.json": meta,
                                "report.md": report(meta, papers, news, rules)})
            db.commit()
            stage.rename(dest)
    return dest, meta
