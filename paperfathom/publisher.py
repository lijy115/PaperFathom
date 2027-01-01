"""Explicit allowlist for the public archive and Pages. Never copy the working directory."""
import hashlib
import os
import json
import re
import shutil
import tempfile
from contextlib import closing, nullcontext
from datetime import date as calendar_date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .quality import formal, assess, report as quality_report, prior as baseline_labels, official
from .catalog import connect, identity, doi_key
from .classifier import ROOT, load_rules
from .digest import issue, local
from .static import stage, resources, aliases
from .pipeline import inspect_text, snapshot
from .reviewer import annotate, refine, assessment
from .news import group, related
from .reading import cues, question, title_guide

FIELDS = """program_check record_type platform isbn edition_checked publication admission_hold linked_published linked_preprint linked_version_of version_of extension_of preprint_record publication_record id kind title authors institutions venue doi arxiv_id pmid connections openalex_id forum_id dblp_id first_public_at published_at
publisher promoted first_indexed_at first_fulltext_at first_abstract_at version_at version online_at issue_at volume issue pmcid first_seen_at last_substantive_update backfill ingestion_mode collected_at category directions domains topics evidence""".split()
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")


def encode(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"))
    inspect_text(text)
    if EMAIL.search(text):
        raise ValueError("contact in public metadata")
    return (text+"\n").encode()


def link(value):
    if not isinstance(value, str) or not value.startswith(("https://","http://")):
        return None
    u = urlsplit(value)
    if not u.hostname or u.username or u.password or u.query or not re.fullmatch(
            r"[a-z0-9.-]+\.[a-z]{2,}", u.hostname):
        return None
    if u.hostname == "github.com" and not re.fullmatch(r"/[\w.-]+/[\w.-]+(?:/releases/tag/[\w.+-]+)?/?",u.path):
        return None
    return "https://"+u.hostname+u.path


def public_row(raw, rules):
    if raw.get("_restored"):
        row = dict(raw["_restored"])
        for key in ("story","check","verdicts","event_aliases","source_updated_at","signals","body_check","ai","material","baseline","ai_state","rechecked","proofread","second_opinion","study","qstudy","deep"):
            if key in raw:
                row[key] = raw[key]
        if raw.get("kind")=="news" and raw.get("collected_at"):
            row["collected_at"]=raw["collected_at"]
        if raw.get("kind")=="news" and raw.get("references"):
            row["attribution"]=dict(row.get("attribution",{}),cited=list(dict.fromkeys(
                row.get("attribution",{}).get("cited",[])+raw["references"]))[:12])
        if raw.get("connections"):
            row["connections"]=raw["connections"]
        return row
    row = {k:raw[k] for k in FIELDS if raw.get(k) is not None}
    for key in ("story","check","verdicts","event_aliases","source_updated_at","signals","body_check","ai","material","baseline","ai_state","rechecked","proofread","second_opinion","study","qstudy","deep"):
        if key in raw:
            row[key]=raw[key]
    row["url"] = link(raw["url"])
    if not row["url"]:
        raise ValueError("invalid origin")
    row["sources"] = sorted(set(raw.get("sources",[])) | {x["source"] for x in raw["observations"]})
    row["added"] = local(row["first_seen_at"])
    row["date"] = local(row.get("first_public_at") or row.get("published_at"))
    row["changed"] = local(row.get("last_substantive_update"))
    if row["kind"] == "paper":
        row.pop("collected_at",None)
        row["authors"] = [x for x in (raw.get("authors") or []) if x and not EMAIL.search(x)]
        row["institutions"] = [x for x in (raw.get("institutions") or []) if x and not EMAIL.search(x)]
        for name, host in [("repository","github.com"),("pdf","arxiv.org")]:
            url = link(raw.get(name))
            if url and urlsplit(url).hostname == host:
                row[name] = url.rstrip("/")
        annotate(raw, row, rules)
        if raw.get("quality"):
            row["quality"]=raw["quality"]
        if raw.get("verification"):
            row["verification"]=raw["verification"]
        if raw.get("index_hash"):
            row["verification"]=dict(via=["crossref","openalex"],abstract_source="openalex",
                                     fingerprint=raw["index_hash"],checked=row["added"])
        if raw.get("abstract") and row["evidence"]=="E1":
            phrases = re.split(r"[.!?。]",raw["abstract"][:4000])
            aim = [s for s in phrases if re.search(
                r"\b(we (?:propose|study|investigate|present|introduce|aim)|our (?:goal|objective)|this (?:work|study|paper))\b|本文",s,re.I)]
            if aim:
                row["goal_terms"] = list(cues({"title":" ".join(aim)[:1500]},rules))[:4]
        for key in ("updates","versions","repo_info","cards","cards_checked","resource_changes"):
            if raw.get(key):
                row[key] = raw[key]
        if raw.get("preserve_labels"):
            for key in ("directions","domains","topics","models","datasets","facets","focus","status"):
                if key in raw:
                    row[key] = raw[key]
    else:
        if raw.get("references") or raw.get("attribution",{}).get("cited"):
            row["attribution"]=dict(cited=list(dict.fromkeys(raw.get("attribution",{}).get("cited",[])+raw.get("references",[])))[:12])
        for name in ("samples","heat_history","event","reports"):
            if raw.get(name):
                row[name]=raw[name]
    return row


def apply_news_edits(reports,edits):
    """A verified correction applies to one exact rendering, never to subsequent evidence."""
    from .bulletin import metadata
    for row in reports:
        edit=edits.get(row["id"])
        story=row.get("story")
        if (not edit or "proposal" in edit or not story or row.get("url")!=edit["source"]
                or not edit["reference"].startswith("https://") or not edit["reason"].strip()
                or story.get("fingerprint")!=edit["fingerprint"]
                or hashlib.sha256(story.get("brief_en","").encode()).hexdigest()!=edit["before"]):
            continue
        if not isinstance(edit.get("brief_en"),str) or not edit["brief_en"].strip():
            continue
        corrected=dict(story,brief_en=edit["brief_en"])
        if "before_zh" in edit or "brief" in edit:
            if (not isinstance(edit.get("brief"),str) or not edit["brief"].strip()
                    or not story.get("brief") or hashlib.sha256(story["brief"].encode()).hexdigest()!=edit.get("before_zh")):
                continue
            corrected["brief"]=edit["brief"]
        metadata(dict(row,story=corrected))
        row["story"]=corrected


def apply_edit(row,edits):
    """Require exact source, rights and attribution for a separately curated rendering."""
    from .ai import sha
    row.pop("editorial",None)
    if row.get("ai_state")=="edited":
        row["ai_state"]="needs_review"
    edit=edits.get(row.get("doi"))
    m=row.get("material",{})
    if (not edit or row.get("ai_state")!="needs_review" or row.get("ai") or row["kind"]!="paper"
            or row.get("status")=="notice" or row.get("alerts") or not m.get("found")
            or m.get("license")!="CC BY 4.0" or not row.get("authors")
            or edit["material"]!=m.get("fingerprint") or edit["title"]!=sha(row["title"])
            or edit["version"]!=row.get("version") or edit["credit"]!=", ".join(row["authors"])):
        return
    row["editorial"]=edit
    row["ai_state"]="edited"


def validate_rows(rows):
    allowed = set(FIELDS) | set("""publisher_rule quartiles promoted url sources added date changed signals body_check quality reading_state display_title venue_kind venue_year proceedings presentation verification repository pdf models datasets facets focus
        grade venue_code status versions live_market event event_aliases source_updated_at event_notice reports chains event_at action signal heat_parts progress heat heat_history beats samples attribution advances evidence_chains discussions latest_report publishers assessment
        story check verdicts desk sections fine_tags nature news_level eligible title_en brief_en source_type summary_from question guided clues ai editorial rechecked proofread second_opinion study qstudy deep material transfer links baseline ai_state brief level reason translation repo_info primary cautions title_zh guide goal_terms track issn updates alerts cards cards_checked resource_changes""".split())
    notices={x["id"] for x in rows if x.get("kind")=="news" and x.get("action") in ("correction","withdrawal")}
    for row in rows:
        for k in ("first_indexed_at","first_fulltext_at","first_abstract_at"):
            if k in row:
                from datetime import datetime
                if not datetime.fromisoformat(row[k]).tzinfo:
                    raise ValueError("missing observation zone")
        if "program_check" in row and (row.get("kind")!="paper" or
                not re.fullmatch(r"[1-9]\d{0,3}-[a-f0-9]{64}",str(row["program_check"]))):
            raise ValueError("conference program receipt")
        if row.get("publisher_rule") not in (None,"publisher","issn","journal","related","pending") or (
                row.get("publisher_rule") and (formal(row) or row.get("focus"))):
            raise ValueError("publisher scope")
        if "quartiles" in row and (not isinstance(row["quartiles"],list) or set(row["quartiles"])-{"Q1","Q2","Q3","Q4"}):
            raise ValueError("invalid JIF quartile")
        if "event_notice" in row and (row.get("kind")!="news" or row["event_notice"] not in notices):
            raise ValueError("invalid notice reference")
        from .ai import check_public
        check_public(row)
        if "connections" in row:
            refs=row["connections"]
            if not isinstance(refs,dict) or any(not re.fullmatch(r"paper-[0-9a-f]{24}",uid) or uid==row["id"]
                    or not isinstance(hints,list) or not hints or set(hints)-{"cites","cited_by","authors","institutions"}
                    for uid,hints in refs.items()):
                raise ValueError("connection")
        if "quality" in row:
            q=row["quality"]
            if (set(q)-{"C","shelves","second","validation","recall","counterparts","depth","readable","decision"}!=set("version previous state level codes basis R P coverage Q confidence model reviewed_at semantic checks".split())
                    or type(q.get("readable",False))!=bool
                    or q.get("decision","pending") not in ("rated","pending","insufficient","disagreement","boundary")
                    or type(q.get("depth",0))!=int or not 0<=q.get("depth",0)<=4
                    or any(not re.fullmatch(r"paper-[0-9a-f]{24}",uid) or set(keys)-{"authors","venue_code","venue_year","index_hash"}
                           for uid,keys in q.get("counterparts",{}).items())
                    or set(q.get("validation",[]))-{"B02","B03"}
                    or any(not re.fullmatch(r"A(?:0[1-9]|10)|B0[23]|model",k) for k in q.get("recall",[]))
                    or q.get("C","limited") not in ("limited","medium","high")
                    or set(q.get("shelves",[]))-{"academic","frontier","venues","open","follow"}
                    or set(q["previous"])!=set(baseline_labels({})) or q["level"]!=row["level"]
                    or any(not 0<=q[k]<=100 for k in ("R","P","coverage"))
                    or q["state"] not in ("NOTICE","INDEXED","REVIEW","RECOMMENDED","FEATURED","EXCLUDED")
                    or formal(row)!=(row["level"]>=2)):
                raise ValueError("quality")
        if set(row.get("verification",{}))-set("via type published issn venue fingerprint abstract_source related preprint_fingerprint doi title checked camera lead lncs access".split()):
            raise ValueError("source receipt")
        if "reading_state" in row and row["reading_state"] not in ("read","licensed","rights","index","restricted","missing","record"):
            raise ValueError("reading state")
        if row.get("proceedings") and link(row["proceedings"])!=row["proceedings"]:
            raise ValueError("proceedings")
        if row.get("ai_state")=="edited" or "editorial" in row:
            edit=row["editorial"]
            if (set(edit)!={"source","credit","license","title","material","version","edited","method",
                            "abstract_zh","one_line","question","approach","findings","gap","reason"}
                    or edit["source"]!="https://doi.org/"+row["doi"]
                    or edit["license"]!="https://creativecommons.org/licenses/by/4.0/"
                    or row.get("ai_state")!="edited" or "brief" in row
                    or any(not isinstance(v,str) or len(v)>8000 for k,v in edit.items() if k!="version")):
                raise ValueError("edited scope")
            copy=dict(row)
            apply_edit(copy,{row["doi"]:edit})
            if copy!=row:
                raise ValueError("edited source")
        if (proposal:=row.get("transfer")) is not None:
            if (set(proposal)!={"kind","question"} or proposal["kind"] not in ("rule","model")
                    or not isinstance(proposal["question"],str) or len(proposal["question"])>420):
                raise ValueError("invalid hypothesis")
        for relation in row.get("links",[]):
            if (set(relation)!={"id","by"} or relation["by"] not in ("arxiv_id","doi","repository","mention","card")
                    or not re.fullmatch(r"(paper|news)-[a-f0-9]{24}",relation["id"])):
                raise ValueError("invalid relation")
        if row.get("kind")=="news":
            from .bulletin import metadata
            metadata(row)
            if any(not re.fullmatch("event-[0-9a-f]{24}",v) for v in row.get("event_aliases",[])):
                raise ValueError("event aliases")
            record=row.get("attribution",{})
            if "event" in row and not re.fullmatch("event-[0-9a-f]{24}",row["event"]):
                raise ValueError("event identity")
            if set(record)-{"org","role","by","confidence","copy","reference","step","cited"}:
                raise ValueError("attribution metadata")
            cited=record.get("cited",[])
            if not isinstance(cited,list) or len(cited)>12 or any(
                    not isinstance(u,str) or link(u)!=u or not re.fullmatch(
                        r"https://(?:arxiv\.org/abs/\d{4}\.\d{4,5}(?:v\d+)?|(?:github\.com|huggingface\.co)/(?:[\w-][\w.-]*/){1,2}[\w-][\w.-]*)",u)
                    for u in cited):
                raise ValueError("unapproved research citation")
            ref=record.get("reference")
            if ref and (not ref.startswith("https://") or not link(ref)):
                raise ValueError("event reference")
            for discussion in row.get("discussions",[]):
                if not re.fullmatch(r"https://news\.ycombinator\.com/item\?id=\d+",discussion):
                    raise ValueError("discussion reference")
            for point in row.get("samples",[]):
                if (len(point) not in (6,7) or not isinstance(point[0],str) or not 0<=point[1]<=100 or
                    any(type(n)!=int or n<0 for n in point[2:6]) or
                    len(point)==7 and (type(point[6]) not in (int,float) or not 0<=point[6]<=100)):
                    raise ValueError("event sample")
        if set(row)-allowed or row.get("kind") not in ("news","paper"):
            raise ValueError("unexpected public field")
        if not re.fullmatch(row["kind"] + r"-[a-f0-9]{24}",row["id"]):
            raise ValueError("public id")
        if row.get("evidence") in ("E0","E1") and row.get("grade")!="U":
            raise ValueError("public grade")
        for field in ("url","repository","pdf"):
            if field in row and (not row[field] or link(row[field]) != row[field]):
                raise ValueError("unsafe public link")
        if set(row.get("repo_info",{}))-{"license","created","pushed","archived","checked"}:
            raise ValueError("unexpected repository field")
        if any(set(x)!={"type","doi"} for x in row.get("updates",[])) or any(set(x)!={"id","reason"} for x in row.get("alerts",[])):
            raise ValueError("unexpected notice")
        for card in row.get("cards",[]):
            if (set(card)!={"url","kind","updated","relation","license","gated"}
                    or card["relation"]!="cites" or card["kind"] not in ("models","datasets")
                    or not link(card["url"]) or urlsplit(card["url"]).hostname!="huggingface.co"):
                raise ValueError("unsafe card")
        for change in row.get("resource_changes",[]):
            if set(change)!={"url","action","at"} or not link(change["url"]):
                raise ValueError("unsafe resource history")
        encode(row)


def retain_analysis(path, prior, rows):
    """Keep previously published readings bound to their original revision, off the hot path."""
    from .ai import read_checked, write_checked
    from .pipeline import inspect_text
    records=read_checked(path)
    current={r["id"]:r for r in rows}
    changed=False
    for old in prior:
        row=current[old["id"]]
        fields=("story",) if old["kind"]=="news" else ("ai","signals","study","qstudy","deep","editorial","material")
        if not any(old.get(key) and old[key]!=row.get(key) for key in fields):
            continue
        # Store only public fields. Never copy private evidence or runner metadata.
        keys=fields+("kind","id","title","version","doi","arxiv_id","title_zh","brief","event","reports","check")
        saved={key:old[key] for key in keys if key in old}
        digest=hashlib.sha256(encode(saved)).hexdigest()
        if digest not in records:
            inspect_text(encode(saved).decode())
            records[digest]=saved
            changed=True
    if changed:
        write_checked(path,records)


# Preserve the original monthly URL. A second part is needed only on busy months.
PART_BYTES=48*1024*1024
MONTH_FILE=re.compile(r"(\d{4}-(?:0[1-9]|1[0-2]))(?:_part(\d{4}))?\.jsonl")


def monthly_parts(month,items,minimum=1):
    """Split only between records. Never leave a retired shard containing stale rows."""
    if not re.fullmatch(r"\d{4}-(?:0[1-9]|1[0-2])",month) or len(items)<minimum:
        raise ValueError("invalid archive month or lost part")
    number=1
    name=month+".jsonl"
    data=bytearray()
    for pos,item in enumerate(items):
        line=encode(item)
        if len(line)>PART_BYTES:
            raise ValueError("oversized metadata record")
        if data and (len(data)+len(line)>PART_BYTES or len(items)-pos<=minimum-number):
            yield name,data
            data=bytearray()
            number+=1
            name=f"{month}_part{number:04d}.jsonl"
        data.extend(line)
    if data:
        yield name,data


# Keep the newest revisions at the original URL. Older volumes are immutable on append.
ISSUE_BYTES=48*1024*1024
ISSUE_PART=re.compile(r"issues_part([0-9]{4})\.json")


def issue_parts(issues, minimum=1):
    """Partition only between complete revisions, including the JSON array framing."""
    if minimum<1 or minimum>max(1,len(issues)):
        raise ValueError("missing issue volume")
    if not issues:
        yield "issues.json",encode([])
        return
    number=1
    batch=bytearray(b"[")
    for pos,row in enumerate(issues):
        data=encode(row)[:-1]
        if len(data)+3>ISSUE_BYTES:
            raise ValueError("oversized issue revision")
        if len(batch)>1 and (len(batch)+len(data)+2>ISSUE_BYTES or len(issues)-pos<=minimum-number):
            batch[-1:]=b"]\n"
            yield f"issues_part{number:04d}.json",batch
            number+=1
            batch=bytearray(b"[")
        batch.extend(data)
        batch.extend(b",")
    batch[-1:]=b"]\n"
    yield "issues.json",batch


def joined_issues(path, files, manifest):
    """Validate and replay older parts before the latest issue file."""
    volumes=sorted(name for name in files if ISSUE_PART.fullmatch(name))
    if {p.name for p in path.glob("issues_part*.json")}!=set(volumes):
        raise ValueError("issue volume inventory")
    if "issues.json" not in files or volumes!=[f"issues_part{i+1:04d}.json" for i in range(len(volumes))]:
        raise ValueError("issue volume order")
    history=[]
    for name in [*volumes,"issues.json"]:
        block=files[name]
        if not isinstance(block,list) or (volumes and not block):
            raise ValueError("empty or invalid issue volume")
        history.extend(block)
    if volumes or "issue_count" in manifest:
        if manifest.get("issue_count")!=len(history):
            raise ValueError("issue volume count")
        keys=[(r["day"],r["revision"]) for r in history]
        if keys!=sorted(keys):
            raise ValueError("issue revision order")
    return history


def archive(path, rows, issues, checks, meta):
    path.mkdir(parents=True, exist_ok=True)
    (path/".gitattributes").write_bytes(b"*.json text eol=lf\n*.jsonl text eol=lf\n")
    groups = {}
    for row in rows:
        groups.setdefault(row["added"][:7], []).append(row)
    files = {"coverage.json":encode(dict(meta=meta, checkpoints=checks))}
    previous=path/"manifest.json"
    known=json.loads(previous.read_bytes())["files"] if previous.is_file() else {}
    minimum=1+sum(bool(ISSUE_PART.fullmatch(k)) for k in known)
    files.update(issue_parts(issues,minimum))
    for month,items in groups.items():
        minimum=sum(k.startswith(month) and k.endswith(".jsonl") for k in known)
        files.update(monthly_parts(month,items,max(1,minimum)))
    sums = {}
    for name, data in files.items():
        sums[name] = hashlib.sha256(data).hexdigest()
        (path/name).write_bytes(data)
    index=dict(schema=1,files=sums,count=len(rows))
    if any(ISSUE_PART.fullmatch(k) for k in sums):
        index["issue_count"]=len(issues)
    (path/"manifest.json").write_bytes(encode(index))


def read_archive(path):
    manifest = json.loads((path/"manifest.json").read_bytes())
    if manifest["schema"] != 1 or manifest["count"] < 1:
        raise ValueError("archive version")
    files, rows = {}, []
    parts={}
    for name,signature in sorted(manifest["files"].items()):
        part=MONTH_FILE.fullmatch(name)
        if part:
            expected=parts.get(part[1],0)+1
            if (expected==1 and part[2]) or int(part[2] or 1)!=expected:
                raise ValueError("archive part order")
            parts[part[1]]=expected
        elif name not in ("issues.json","coverage.json") and not ISSUE_PART.fullmatch(name):
            raise ValueError("invalid archive name")
        data = (path/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != signature:
            raise ValueError("archive checksum")
        if name.endswith(".jsonl"):
            batch=list(map(json.loads,data.splitlines()))
            if not batch or any(row.get("added","")[:7]!=part[1] for row in batch):
                raise ValueError("archive part month")
            rows.extend(batch)
        else:
            files[name] = json.loads(data)
    if not len(rows) == len({r["id"] for r in rows}) == manifest["count"]:
        raise ValueError("archive identities")
    validate_rows(rows)
    ids = {row["id"] for row in rows}
    if any(set(row.get("connections",{}))-ids for row in rows):
        raise ValueError("unknown connection")
    seen = set()
    history=joined_issues(path,files,manifest)
    for item in history:
        if (item["day"],item["revision"]) in seen or any(
                set(keys)-ids for keys in item["groups"].values()):
            raise ValueError("issue reference")
        seen.add((item["day"],item["revision"]))
    return rows, history, files["coverage.json"]


def restore(root=ROOT):
    folder = root/"data"
    path = folder/"paperfathom.sqlite3"
    if path.exists():
        raise ValueError("restore requires an empty target")
    rows, issues, coverage = read_archive(folder/"public")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        staged = Path(temp)/"catalog.sqlite3"
        rebuild(staged,rows,issues,coverage)
        from .pipeline import scan_database
        scan_database(staged)
        # Atomic, same volume, fails if another operation created the target.
        path.hardlink_to(staged)
    print("restored",len(rows),"records",len(issues),"issue revisions")


def rebuild(path, rows, issues, coverage):
    with closing(connect(path)) as db, db:
        for x in rows:
            raw = dict(x, observations=[], _restored=x, mentions=dict(
                models=x.get("models",[]), datasets=x.get("datasets",[])))
            db.execute("INSERT INTO entries VALUES(?,?,?,?,?)",
                       (x["id"], x["kind"], x["first_seen_at"], x["first_seen_at"], json.dumps(raw, ensure_ascii=False)))
            for key in identity(x)[0]:
                db.execute("INSERT INTO aliases VALUES(?,?)",(x["kind"]+":"+key,x["id"]))
        for i in issues:
            db.execute("INSERT INTO issues VALUES(?,?,?)",(i["day"],i["revision"],json.dumps(i,ensure_ascii=False)))
        db.executemany("INSERT INTO checkpoints VALUES(?,?,?,?)",coverage["checkpoints"])
        meta = coverage["meta"]
        db.execute("INSERT INTO runs VALUES(?,?,?)",("restored",meta["stamp"],json.dumps(meta["health"])))


def attach_notices(rows):
    """Only apply publisher notices with an exact target DOI and distinct notice identity."""
    by_doi = {doi_key(r["doi"]):r for r in rows if r.get("doi") and r["kind"]=="paper"}
    for notice in rows:
        if "crossref" not in notice.get("sources",[]) or not doi_key(notice.get("doi")):
            continue
        for update in notice.get("updates",[]):
            identifier = doi_key(update.get("doi"))
            if not identifier or update.get("type") not in ("withdrawal","correction","retraction","expression_of_concern"):
                continue
            notice.update(status="notice",focus=False)
            target = by_doi.get(identifier)
            if target and target is not notice:
                alert = dict(id=notice["id"],reason=update["type"])
                if alert not in target.setdefault("alerts",[]):
                    target["alerts"].append(alert)
                target.update(focus=False,status="notice",grade="U")


def atlas(rows,day):
    """Count distinct papers on known first-public days, using the same dates as the library."""
    from datetime import date,timedelta
    from collections import Counter
    from itertools import combinations
    out={}
    for span in (7,30):
        days=[(date.fromisoformat(day)-timedelta(days=i)).isoformat() for i in reversed(range(span))]
        fields={k:[0]*span for k in "A01 A02 A03 B02 B03 A06 A04 A05".split()}
        edges,models=Counter(),Counter()
        ids=set()
        for r in rows:
            d=(r.get("first_public_at") or "")[:10]
            if d not in days or r["id"] in ids:
                continue
            ids.add(r["id"])
            tags=sorted(fields.keys()&set(r["directions"]+r["domains"]))
            for k in tags:
                fields[k][days.index(d)]+=1
            edges.update("-".join(pair) for pair in combinations(tags,2))
            models.update(sorted(set(r.get("models",[]))))
        out[str(span)]=dict(start=days[0],end=day,sample=len(ids),fields=fields,edges=edges,models=models.most_common(5))
    return out


def feedback_text(value,limit):
    """Plain excerpts only. Reject an entire field before clipping, including hidden tails."""
    if not isinstance(value,str) or EMAIL.search(value) or re.search(
            r"(?i)@|[<>\\]|https?://|[a-z]:/|(?:^|\s)/(?:\w+/)|\x60|!\[|(?:\+?\d[ .()-]*){7}|"
            r"password|secret|passwd|token|api[ _-]?key|bearer|traceback|私人|身份证|手机号|电话|密码|密钥|"
            r"gh[pousr]_|github_pat_|sk-|[a-z\d_-]{28,}|[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e]",value):
        return ""
    text=" ".join(value.split())
    return text[:limit]+("…" if len(text)>limit else "")


def board_snapshot(fetch):
    """Only re-publish excerpts explicitly reviewed after the last edit. No private archive."""
    records=[]
    for issue in fetch("issues?state=all&sort=updated&per_page=50"):
        if "pull_request" in issue or issue.get("locked") or issue.get("state") not in ("open","closed"):
            continue
        tags={v["name"] for v in issue["labels"]}
        if "public-feedback" not in tags:
            continue
        number=issue["number"]
        events=fetch(f"issues/{number}/events?per_page=100")
        approved=max((e["created_at"] for e in events if e.get("event")=="labeled"
                      and e.get("label",{}).get("name")=="public-feedback"
                      and (e.get("actor") or {}).get("id")==212563614),default="")
        if not approved or issue["updated_at"]>approved:
            continue
        item={k:issue[k] for k in ("number","state","comments","created_at","title","body")}
        item.update(approved=True,login=issue["user"]["login"],category=issue["title"].split("]")[0].lstrip("["),
                    progress="resolved" if issue["state"]=="closed" and issue.get("state_reason")=="completed"
                    else "working" if "in-progress" in tags else "planned" if "planned" in tags else "")
        if item["comments"]:
            responses=fetch(f"issues/{number}/comments?per_page=100")
            for r in responses:
                if (r.get("user",{}).get("id")==212563614 and r.get("author_association")=="OWNER"
                        and r["updated_at"]<=approved):
                    item.update(reply=r["body"],replied=r["created_at"])
        records.append(item)
    return public_board(json.dumps(records))


def public_board(value):
    """Keep legacy metadata, require explicit approval for any public excerpts."""
    if not value:
        return None
    labels="留言|功能建议|网站问题|论文推荐|论文纠错|新闻纠错|热点纠错|数据来源推荐|开源项目补充|其他反馈".split("|")
    english="Message|Feature request|Site issue|Suggest a paper|Paper correction|News correction|Signal correction|Suggest a source|Open project|Other".split("|")
    categories={k:i for group in (labels,english) for i,k in enumerate(group)}
    try:
        result=[]
        categories.update({"问题反馈":2,"推荐来源":7,"Report a problem":2,"Suggest a source":7,"推荐会刊":10,"Suggest venue":10,"开源项目":8,"Open source":8,"内容纠错":11,"Correction":11})
        for item in json.loads(value)[:50]:
            if (type(item["number"])==int and item["number"]>0 and item["state"] in ("open","closed")
                and type(item["comments"])==int and item["comments"]>=0
                and re.fullmatch(r"\d{4}-\d\d-\d\d",item["created_at"][:10])):
                result.append(dict(number=item["number"],created_at=item["created_at"][:10],
                                   state=item["state"],comments=item["comments"],category=categories.get(item.get("category"),9)))
                if item.get("approved") is True:
                    title=feedback_text(item.get("title"),100)
                    body=feedback_text(item.get("body"),280)
                    login=item.get("login","")
                    if not title or not body or not re.fullmatch("[a-zA-Z0-9-]{1,39}",login):
                        result.pop()
                        continue
                    row=result[-1]
                    row.update(title=title,excerpt=body,login=login)
                    progress=item.get("progress")
                    if progress in (("resolved",) if row["state"]=="closed" else ("working","planned")):
                        row["progress"]=progress
                    reply=feedback_text(item.get("reply"),230)
                    if reply and re.fullmatch(r"\d{4}-\d\d-\d\d",item.get("replied","")[:10]):
                        row.update(reply=reply,replied=item["replied"][:10])
        return result
    except (ValueError,TypeError,KeyError):
        return None


def views(site,catalog):
    """Only send the landing selections at startup. Detail payloads are separate by month."""
    rows = sorted(catalog["rows"],key=lambda x:(x["date"],bool(x.get("focus"))),reverse=True)
    all_papers = [r for r in rows if r["kind"]=="paper"]
    papers = [r for r in all_papers if formal(r)]
    news = [r for r in rows if r["kind"]=="news"]
    events = [r for r in news if r["id"]==r["reports"][0]]
    sources = {}
    for r in events:
        if not r.get("eligible"):
            continue
        sources.setdefault(r["sources"][0],r)
    available=[r for r in events if r.get("eligible")]
    from .news import ranking
    picks=ranking(available,catalog["meta"].get("news_window",24))[:3]
    picks.extend(r for r in list(sources.values())[:5] if r not in picks)
    picks.extend(r for r in available[:5] if r not in picks)
    focus = sorted((r for r in papers if r.get('focus') or r.get('level',0)>=3),key=lambda r:r.get('level',0),reverse=True)
    picks_today=set(catalog["issues"][0].get("stats",{}).get("picks",[])) if catalog["issues"] else set()
    focus.sort(key=lambda r:r["id"] not in picks_today)
    projects = [r for r in all_papers if r.get("repository") or r.get("cards")]
    links = {r["repository"] for r in projects if r.get("repository")}
    links.update(x["url"] for r in projects for x in r.get("cards",[]))
    summary = dict(atlas=atlas(papers,catalog["meta"]["day"]) if catalog["meta"].get("day") else {},papers=len(papers),candidates=len(all_papers),featured=sum(x.get("level")==4 for x in papers),news=len(events),resources=len(links),matrix={},added={},changed={})
    for r in papers:
        for k in ("added","changed"):
            if r.get(k):
                summary[k][r[k]] = summary[k].get(r[k],0)+1
        for a in set(r["directions"]):
            for b in set(r["domains"]):
                summary["matrix"][a+b] = summary["matrix"].get(a+b,0)+1
    for k in ("added","changed"):
        summary[k] = dict(sorted(summary[k].items())[-90:])
    featured = {r["id"]:r for r in papers[:6]+focus[:4]+picks[:5]+projects[:4]}
    shell = {k:v for k,v in catalog.items() if k not in ("rows","issues","meta","pulse")}
    meta = catalog["meta"]
    health = {k:{n:x for n,x in h.items() if n not in ("queue","identified","receipts","topic_through","history_check","prior_poll","rejected","validators","feed_url","homepage","display_name","source_id","organization","last_attempt_at","last_success_at","last_content_at","failure_count","next_retry_at")} for k,h in meta["health"].items()}
    # Daily audit membership can exceed the size of every other startup field
    # combined. Full issue lists stay in the reading and library projections.
    meta={k:v for k,v in meta.items() if k!="counts"}
    entries = resources(rows)
    from .static import collections
    shelves=collections(all_papers)
    shell.update(meta=dict(meta,health=health),summary=summary,
                 collections={k:{n:v for n,v in group.items() if n!="ids"}|{"count":len(group["ids"])}
                              for k,group in shelves.items()},
                 resources={k:v["id"] for k,v in entries.items()},
                 resourceAliases={a:r["id"] for r in entries.values() for a in r["aliases"]},
                 paperAliases=aliases([r for r in all_papers if "url" in r]))
    chunks = site/"records"
    chunks.mkdir(exist_ok=True)
    allowed = set()
    def write(name,value):
        raw = encode(value)
        token = hashlib.sha256(raw).hexdigest()[:16]
        filename = name+"-"+token+".json"
        allowed.add(filename)
        dest = chunks/filename
        if not dest.exists() or dest.read_bytes()!=raw:
            dest.write_bytes(raw)
        return "./records/"+filename
    index, months = [],{}
    trim = {"signals","body_check","ai","editorial","study","qstudy","deep","material","links","transfer","assessment","question","versions","guide","guided","goal_terms","resource_changes","issn","cautions"}
    # A search row already contains the bibliographic fields. Keep the exact
    # title and restore any fields reduced or derived by the index below.
    detail=trim|{"id","title","quality","backfill","has_revision","activity","indexedDay","groups"}
    memberships={}
    for key,g in shelves.items():
        for uid in g["ids"]:
            memberships.setdefault(uid,[]).append(key)
    for paper in all_papers:
        date = paper["date"][:7]
        month = date if re.fullmatch(r"\d{4}-\d{2}",date) else "unknown"
        months.setdefault(month,[]).append(paper)
    for month,batch in months.items():
        for start in range(0,len(batch),128):
            page = batch[start:start+128]
            url = write(month+"-"+str(start//128),[{k:v for k,v in row.items() if k in detail} for row in page])
            for row in page:
                summary_row={k:v for k,v in row.items() if k not in trim}
                if len(row.get("versions",{}))>1:
                    summary_row["has_revision"]=True
                if row.get("first_indexed_at"):
                    from .health import historical
                    admitted=local(row["first_indexed_at"])
                    cutoff=(calendar_date.fromisoformat(admitted)-timedelta(days=7)).isoformat()
                    summary_row["indexedDay"]=admitted
                    summary_row["backfill"]=historical(row.get("date"),cutoff)
                changes={"version":[*row.get("versions",{}).values()],"reading":[row.get("first_fulltext_at"),row.get("first_abstract_at"),(row.get("ai") or {}).get("at")],
                         "open":[j.get("at") for j in row.get("resource_changes",[])]}
                for url_key in [row.get("repository"),*(item.get("url") for item in row.get("cards",[]))]:
                    if url_key in entries:
                        changes["open"].append(meta.get("resource_dates",{}).get(entries[url_key]["id"]))
                if row.get("version") not in (None,"v1"):
                    changes["version"].append(row.get("version_at"))
                summary_row["activity"]={k:sorted({local(v) for v in vals if v}) for k,vals in changes.items() if any(vals)}
                if row.get("quality"):
                    summary_row["quality"]={k:v for k,v in row["quality"].items() if k in
                        ("state","level","R","P","Q","depth","readable","shelves","semantic","C","coverage","version","codes")}
                index.append(dict(summary_row,part=url,groups=memberships.get(row["id"],[])))
    pulse = catalog.get("pulse",{})
    events = pulse.get("events",[])
    projects = [r for r in events if r.get("rid") and r["url"] not in entries]
    summary["newResources"]={}
    for date in meta.get("resource_dates",{}).values():
        if date:
            summary["newResources"][date]=summary["newResources"].get(date,0)+1
    summary.update(trending=sum(r["current"] for r in events),
                   projects=len(projects), resources=len(links)+len(projects))
    home = [r for r in events if r["current"] and not r["news"]][:8]
    decks = home+[r for r in projects if r not in home][:5]
    shell["pulse"] = dict(pulse,events=decks)
    # Full series and provenance are scoped to the standalone event document.
    headlines=[]
    for item in news:
        lean={k:v for k,v in item.items() if k not in ("heat_history","heat_parts","samples","ai","story","check","verdicts")}
        if item.get("ai"):
            lean["ai"]={"prompt":item["ai"]["prompt"],"basis":item["ai"]["basis"]}
        if item.get("check",{}).get("recovered"):
            lean["recovered"]=True
        lean["samples"]=item.get("samples",[])[-2:]
        lean["heat_parts"]={k:v for k,v in item.get("heat_parts",{}).items() if k==str(meta.get("news_window",24))}
        headlines.append(lean)
    from .news import instant
    current={x["event"] for x in available if
             0<=(instant(meta["stamp"])-instant(x["event_at"])).total_seconds()<=30*86400}
    keep=set("""id kind date title title_zh title_en brief brief_en url desk sections fine_tags backfill recovered nature sources source_type
                event event_at latest_report published_at reports advances heat chains evidence_chains live_market
                discussions publishers progress samples beats eligible news_level summary_from event_aliases
                category links action signal event_notice""".split())
    wire=[]
    for row in headlines:
        if row["event"] in current:
            story={k:v for k,v in row.items() if k in keep}
            story["attribution"]={k:v for k,v in row["attribution"].items() if k in ("org","copy","role")}
            wire.append(story)
    if news:
        shell["wire"]=write("wire",dict(news=wire,pulse=pulse))
    directory=shell.pop("directory",{})
    shell.update(reading=write("reading",dict(issues=catalog["issues"],news=headlines,pulse=pulse,directory=directory)),
                 search=[write("search-"+str(i//160),index[i:i+160]) for i in range(0,len(index),160)])
    # Paper filters need the venue directory and issue statistics, never the news archive.
    # A topic or linked resource can span several pages. Keep every contributing
    # page so restoring mixed library items preserves attribution and order.
    positions={r["id"]:i//160 for i,r in enumerate(index)}
    topics={}
    for r in index:
        for topic in r.get("topics",[]):
            topics.setdefault(topic,set()).add(positions[r["id"]])
    shell["library"]=write("library",dict(directory=directory,positions=positions,
        topicPages={k:sorted(v) for k,v in topics.items()},
        resourcePages={v["id"]:sorted({positions[x["id"]] for x in v["papers"]}) for v in entries.values()},
        issues=[{k:i[k] for k in ("day","number","stats","groups") if k in i} for i in catalog["issues"]]))
    for file in chunks.iterdir():
        if file.name not in allowed:
            if file.is_symlink() or not re.fullmatch(r"(?:reading|library|wire|search-\d+|(?:unknown|\d{4}-\d{2})-\d+)-[a-f0-9]{16}\.json",file.name):
                raise ValueError("unexpected deployment payload")
            # Only generated, content-addressed public projections. Never touch the archive.
            file.unlink()
    shell["rows"] = [{k:v for k,v in item.items() if k in (
        "id","kind","date","title","title_zh","sources","status","directions","domains","topics","authors",
        "repository","cards","reports","event_notice","venue_code","added","changed","version","focus",
        "display_title","level","desk","sections","fine_tags","backfill","nature","news_level","source_type","title_en","brief_en","eligible","event_at","latest_report","heat","chains","advances","brief","ai_state","url","action","category","event")} for item in featured.values()]
    for item in shell["rows"]:
        info=featured[item["id"]].get("quality",{})
        if "depth" in info:
            item["quality"]={"depth":info["depth"],"P":info["P"]}
    shell["issues"]=[]
    for issue in catalog["issues"][:1]:
        stats=issue.get("stats")
        if stats:
            stats={k:stats[k] for k in ("indexed","changed","picks","status","news_status") if k in stats}
        shell["issues"].append(dict(day=issue["day"],number=issue["number"],stats=stats))
    shell["revision"] = hashlib.sha256(encode(shell)).hexdigest()[:16]
    (site/"start.json").write_bytes(encode(shell))


def rate_paper(row,rules,day,previous,cache):
    """Use the final labels for the rubric on both first publish and replay."""
    from .ai import evaluate, cached_review
    from .quality import material_state
    from .deep import attach
    attach(row,cache)
    row["reading_state"]=material_state(row)
    row["assessment"] = {}
    evaluate(row,rules)
    assess(row,rules,day,previous,cached_review(row,cache),cached_review(row,cache,True))
    # Derive prompts and cautions from the resolved axes on both ingestion and replay.
    final=dict(row,models=row.get("models",[]))
    refine(final,rules)
    row["cautions"]=final["cautions"]
    row["question"]=question(row)
    row["assessment"] = {**assessment(row,rules["scoring"]),**row["assessment"]}


def publish(root=ROOT, persist=False, *, prepare_digest=False, checkpoint=False):
    # An intermediate AI settlement is a verified archive, never a Pages artifact.
    if checkpoint and (not persist or prepare_digest):
        raise ValueError("a checkpoint requires archive persistence")
    rules = load_rules(root)
    rules["sources"]["sources"].update(rules["sources"].get("daily_feeds",{}))
    rules["sources"]["sources"].update(rules["sources"].get("extensions",{}))
    rules["sources"]["sources"].update(rules["sources"].get("directories",{}))
    rules["sources"]["sources"].update(rules["sources"].get("preprints",{}))
    folder = root/"data"
    path = folder/"paperfathom.sqlite3"
    if not path.exists():
        raise ValueError("missing catalog")
    with closing(connect(path)) as db, db:
        latest = db.execute("SELECT stamp,health FROM runs ORDER BY stamp DESC,rowid DESC LIMIT 1").fetchone()
        if not latest:
            raise ValueError("run update before publishing")
        stamp, health = latest[0], json.loads(latest[1])
        if not any(h["statuses"].get("ok") or h["statuses"].get("unchanged") for h in health.values()):
            from .pipeline import isolated_failure
            source=folder/"public"
            if not (source/"manifest.json").is_file() or not isolated_failure(health,read_archive(source)[2]["meta"]["health"]):
                raise ValueError("no healthy sources")
        # A feed-only recovery preserves the actual timestamp of each paper source.
        for timestamp, payload in db.execute("SELECT stamp,health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for name, value in json.loads(payload).items():
                health.setdefault(name,value).setdefault("checked_at",timestamp)
            if set(health) >= set(rules["sources"]["sources"]):
                break
        rows = [public_row(json.loads(payload),rules)
                for payload, in db.execute("SELECT payload FROM entries ORDER BY id")]
        attach_notices(rows)
        versions = {}
        for uid, event, detail, observed in db.execute(
                "SELECT id,event,detail,stamp FROM lifecycle ORDER BY stamp,event"):
            if event == "version":
                versions.setdefault(uid, {})[detail] = observed
        for row in rows:
            if row["id"] in versions:
                row.setdefault("versions", {}).update(versions[row["id"]])
        if not rows or not any(x["kind"]=="paper" for x in rows):
            raise ValueError("no papers")
        translations = json.loads((root/"rules"/"titles.yaml").read_text("utf8"))
        edit_path=root/"rules"/"edits.yaml"
        edits=json.loads(edit_path.read_bytes()) if edit_path.is_file() else {}
        selected = {}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='readings'").fetchone():
            selected = {k:json.loads(v) for k,v in db.execute("SELECT id,labels FROM readings ORDER BY rowid")}
        from .ai import current, read_checked
        cache = read_checked(folder/"public"/"reviews.json")
        from . import publication
        editions=read_checked(folder/"public"/"editions.json")
        receipts = read_checked(folder/"public"/"verification.json")
        originals = {r["id"]:r.get("quality",{}).get("previous",baseline_labels(r)) for r in rows}
        for row in rows:
            current(row)
            if row["kind"]=="paper":
                official(row,receipts.get(row["id"]))
                publication.apply(row,editions,rules["watchlist"],local(stamp))
                refine(row,rules)
                words = cues(row,rules)
                preferred = [k for k in selected.get(row["id"],[]) if k in words]
                row["clues"] = {k:words[k] for k in dict.fromkeys(preferred+list(words))}
                row["guide"] = title_guide(row,translations)
                row["guided"] = preferred
            apply_edit(row,edits)
            row.pop("brief",None)
            row.pop("translation",None)
            if row.get("title_zh") and row["kind"]=="paper":
                row["translation"]="reference"
            if row.get("ai"):
                row.setdefault("translation","ai")
                row["title_zh"]=row["title_zh"] if row.get("translation")=="reference" else row["ai"]["title_zh"]
                row["brief"]=row["ai"]["one_line"]
                if row.get("signals",{}).get("note"):
                    row["brief"]=row["signals"]["note"]["guide"]
        from .pulse import project, classify as beats
        for r in rows:
            if r["kind"]=="news":
                r["beats"]=beats(r["title"])
                r.setdefault("event","event-"+r["id"].split("-")[-1])
        from .news import historical_report
        # A recovered URL must not replace an existing live attribution for this discussion.
        scoring_rows=[r for r in rows if r["kind"]!="news" or not historical_report(r)]
        community=project(folder/"public"/"pulse.json",scoring_rows)["events"]
        policy=dict(rules["scoring"]["event_attention"],window_hours=rules["scoring"]["news"]["window_hours"],sources=rules["sources"]["sources"])
        from .bulletin import merge_cache, prepare, promote
        reports=[r for r in rows if r["kind"]=="news"]
        merge_cache(reports,read_checked(folder/"public"/"newsroom.json"))
        apply_news_edits(reports,edits)
        prepare(reports,policy)
        # Score at publication even when this is an editorial or expiry-only run.
        # Individual source timestamps and the observed sampling history never move.
        from .news import instant
        observed=os.getenv("PF_BUILD_AT") or stamp
        if instant(observed)>instant(stamp):
            stamp=observed
        group(reports,stamp,policy,community)
        promote(reports)
        from .markets import sections
        sections(reports,policy["sources"])
        related(rows)
        for report in reports:
            db.execute("INSERT OR IGNORE INTO heat VALUES(?,?,?)",
                       (report["event"],stamp,json.dumps(report["heat"])))
        for row in rows:
            if row["kind"]=="paper":
                from .reviewer import transfer_question
                rate_paper(row,rules,local(stamp),originals[row["id"]],cache)
                row.pop("transfer",None)
                hypothesis=transfer_question(row)
                if hypothesis:
                    row["transfer"]=hypothesis
        from .catalog import counterpart_review
        counterpart_review(rows)
        from .serials import enforce, directory
        enforce(rows,rules["watchlist"])
        partition=publication.manage(rows,rules["watchlist"])
        from .health import tasks
        pulse=project(folder/"public"/"pulse.json",rows)
        threads={link:r for r in reports for link in r["discussions"] if r["reports"][0]==r["id"]}
        for hit in pulse["events"]:
            match=next((threads[i["discussion"]] for i in hit["items"] if i.get("discussion") in threads),None)
            if match:
                hit.update(news=match["id"],event=match["event"])
        previous_file=folder/"public"/"coverage.json"
        prior_meta=json.loads(previous_file.read_bytes())["meta"] if previous_file.is_file() else {}
        old_tasks=prior_meta.get("tasks",{})
        work=tasks(health,old_tasks,rows,pulse,[],rules["sources"]["sources"])
        papers_run=work["papers"]
        from .health import transitions,bootstrap,daily_counts
        previous={}
        receipts={}
        counts=prior_meta.get("counts",{})
        if previous_file.is_file():
            if prior_meta.get("metrics_version",0)<2 and os.getenv("PF_BOOTSTRAP")=="1":
                previous,observations,receipts,successful=bootstrap(folder/"public")
                if successful and not papers_run.get("last_success_at"):
                    papers_run.update(last_success_at=successful,last_success_day=local(successful))
                counts=dict(counts,observations=observations)
            else:
                previous={r["id"]:r for r in read_archive(folder/"public")[0]}
        transitions(rows,previous,observed)
        for row in rows:
            old=previous.get(row["id"])
            if old and old.get("level")==1 and formal(row) and not old.get("first_indexed_at"):
                row["promoted"]=True
        dates=prior_meta.get("resource_dates",{}).copy()
        for rid,first in receipts.items():
            dates[rid]=min(dates.get(rid,first),first)
        linked=resources(rows)
        old_links=resources(previous.values())
        for url,item in linked.items():
            if previous and url not in old_links:
                dates.setdefault(item["id"],local(observed))
        for event in pulse["events"]:
            if event.get("rid"):
                dates.setdefault(event["rid"],local(event["first"]))
        current={x["id"] for x in linked.values()}|{x["rid"] for x in pulse["events"] if x.get("rid")}
        day=local(papers_run.get("finished_at"))
        if (papers_run["status"] in ("partial","success") and day==local(stamp)==local(observed)):
            counts=daily_counts(rows,day,health,papers_run,{k:d for k,d in dates.items() if k in current},counts)
            counts["day"]=day
            # Stable ordering keeps a community counter refresh from creating an issue revision.
            projects={x["id"]:x["name"] for x in linked.values()}
            projects.update({x["rid"]:x["title"] for x in pulse["events"] if x.get("rid")})
            selected=[dict(id=k,title=projects[k]) for k in counts["resources"][:6]]
            from .digest import compose, editorial
            bundle=compose(day,rows,counts,pulse,linked,work,rules["sources"]["sources"])
            if prepare_digest:
                db.rollback()
                return bundle
            issue(db,rows,observed,stats=counts,cache=cache,projects=selected,digest=editorial(bundle,cache))
        elif prepare_digest:
            db.rollback()
            return None
        revisions = [json.loads(x[0]) for x in db.execute("SELECT payload FROM issues ORDER BY day,revision")]
        issues = list(reversed(list({x["day"]:x for x in revisions}.values())))
        checks = db.execute("SELECT * FROM checkpoints ORDER BY source,topic").fetchall()
        meta = dict(stamp=stamp, day=local(stamp), news_window=policy["window_hours"], health=health, gaps=sum(len(json.loads(x[3])) for x in checks))
        from .recovery import sampling, coverage
        for key in rules["sources"]["directories"]:
            if key in health:
                ids=set(health[key].get("identified",{}))
                if ids:
                    health[key]["indexed_entries"]=sum(r["id"] in ids and formal(r) for r in rows)
        from .collector import material_checks
        receipts_by_host=material_checks(folder,prior_meta)
        if receipts_by_host:
            meta["material_checks"]=receipts_by_host
        missing=sampling(meta,prior_meta,folder,rules["sources"]["sources"])
        coverage(meta,reports,rules,missing)
        meta["tasks"]=tasks(health,old_tasks,rows,pulse,issues,rules["sources"]["sources"])
        from .health import freshness
        meta.update(counts=counts,metrics_version=2,resource_dates=dates,
                    freshness=freshness(health,rows,pulse,rules["sources"]["sources"],stamp))
        if counts and counts.get("day")==day:
            meta["tasks"]["papers"]=dict(papers_run,new_candidates=len(counts["candidates"]),
                new_indexed=len(counts["indexed"]),updated_records=len(counts["changed"]),
                backfilled_records=len(counts["backfill"]))
        meta["partition"]=partition
        meta["quality"]=quality_report(rows,health,meta["gaps"])
        meta["quality"]["raw"]=sum(h.get("returned",0) for k,h in health.items()
                                     if rules["sources"]["sources"].get(k,{}).get("kind")=="paper")
        from .quality import audit_release
        audit_release(rows,issues,meta,folder/"public")
        from .ai import priced
        reason=("pending_quota" if "pending_quota" in meta["quality"]["warnings"] else
                "price_expired" if not priced(local(observed)) else None)
        if reason:
            for key in ("reading","assessment"):
                meta["tasks"][key].update(status="waiting",error_category=reason)
        if len(rows)>=100:
            print("Quality",json.dumps(meta["quality"],sort_keys=True))
        catalog = dict(directory=directory(rules["watchlist"]),checklist=rules["scoring"]["checklist"],meta=meta, rows=rows, issues=issues, version=(root/"VERSION").read_text().strip(),
                       sources={k:v["label"] for k,v in rules["sources"]["sources"].items()},
                       axes={k:d["values"] for k,d in rules["taxonomy"]["dimensions"].items() if k in "AB"},
                       topics={k:v[0] for k,v in rules["watchlist"]["topics"].items()})
        catalog["pulse"]=pulse
        validate_rows(rows)
        with nullcontext() if checkpoint else stage(root,catalog,views,encode):
            if persist:
                target = folder/"public"
                if (target/"manifest.json").exists():
                    prior, history, _ = read_archive(target)
                    if {x["id"] for x in prior}-{x["id"] for x in rows} or any(i not in revisions for i in history):
                        raise ValueError("archive regression")
                    def permalinks(batch):
                        return {key for r in batch if r["kind"]=="news" and r.get("event")
                                for key in (r["event"],*r.get("event_aliases",[]))}
                    if permalinks(prior)-permalinks(rows):
                        raise ValueError("missing historical event permalink")
                    retain_analysis(target/"readings.json",prior,rows)
                archive(target, rows, revisions, checks, meta)
                read_archive(target)
                # The archive owns final results. Keep only not-yet-ingested cache records.
                pending=target/"newsroom.json"
                if pending.exists():
                    from .ai import write_checked
                    missing=read_checked(pending)
                    for r in reports:
                        missing.pop(r["id"],None)
                    write_checked(pending,missing)
    print("checkpointed" if checkpoint else "published", len(rows), "records", len(issues), "issues", len(revisions), "revisions",meta["gaps"],"gaps")
