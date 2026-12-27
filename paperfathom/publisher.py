"""Explicit allowlist for the public archive and Pages. Never copy the working directory."""
import hashlib
import json
import re
import shutil
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from .catalog import connect, identity
from .classifier import ROOT, load_rules
from .digest import issue, local, feed
from .pipeline import inspect_text, snapshot
from .reviewer import annotate, refine
from .news import group
from .reading import cues, question, title_guide

FIELDS = """id kind title authors institutions venue doi arxiv_id pmid first_public_at published_at
version_at version first_seen_at last_substantive_update category directions domains topics evidence""".split()
ASSETS = ("index.html", "app.js", "style.css", "mark.svg")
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
    if u.hostname == "github.com" and not re.fullmatch(r"/[\w.-]+/[\w.-]+/?",u.path):
        return None
    return "https://"+u.hostname+u.path


def public_row(raw, rules):
    if raw.get("_restored"):
        return raw["_restored"]
    row = {k:raw[k] for k in FIELDS if raw.get(k) is not None}
    row["url"] = link(raw["url"])
    if not row["url"]:
        raise ValueError("invalid origin")
    row["sources"] = sorted(set(raw.get("sources",[])) | {x["source"] for x in raw["observations"]})
    row["added"] = local(row["first_seen_at"])
    row["date"] = local(row.get("first_public_at") or row.get("published_at"))
    row["changed"] = local(row.get("last_substantive_update"))
    if row["kind"] == "paper":
        row["authors"] = [x for x in (raw.get("authors") or []) if x and not EMAIL.search(x)]
        row["institutions"] = [x for x in (raw.get("institutions") or []) if x and not EMAIL.search(x)]
        for name, host in [("repository","github.com"),("pdf","arxiv.org")]:
            url = link(raw.get(name))
            if url and urlsplit(url).hostname == host:
                row[name] = url.rstrip("/")
        annotate(raw, row, rules)
        if raw.get("abstract") and row["evidence"]=="E1":
            phrases = re.split(r"[.!?。]",raw["abstract"][:4000])
            aim = [s for s in phrases if re.search(
                r"\b(we (?:propose|study|investigate|present|introduce|aim)|our (?:goal|objective)|this (?:work|study|paper))\b|本文",s,re.I)]
            if aim:
                row["goal_terms"] = list(cues({"title":" ".join(aim)[:1500]},rules))[:4]
        for key in ("versions","repo_info","cards","cards_checked","resource_changes"):
            if raw.get(key):
                row[key] = raw[key]
        if raw.get("preserve_labels"):
            for key in ("directions","domains","topics","models","datasets","facets","focus","status"):
                if key in raw:
                    row[key] = raw[key]
    elif raw.get("heat_history"):
        row["heat_history"] = raw["heat_history"]
    return row


def validate_rows(rows):
    allowed = set(FIELDS) | set("""url sources added date changed repository pdf models datasets facets focus
        grade venue_code status versions event reports chains event_at progress heat heat_history assessment
        question guided clues repo_info primary cautions title_zh guide goal_terms track issn cards cards_checked resource_changes""".split())
    for row in rows:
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
        for card in row.get("cards",[]):
            if (set(card)!={"url","kind","updated","relation","license","gated"}
                    or card["relation"]!="cites" or card["kind"] not in ("models","datasets")
                    or not link(card["url"]) or urlsplit(card["url"]).hostname!="huggingface.co"):
                raise ValueError("unsafe card")
        for change in row.get("resource_changes",[]):
            if set(change)!={"url","action","at"} or not link(change["url"]):
                raise ValueError("unsafe resource history")
        encode(row)


def archive(path, rows, issues, checks, meta):
    path.mkdir(parents=True, exist_ok=True)
    (path/".gitattributes").write_bytes(b"*.json text eol=lf\n*.jsonl text eol=lf\n")
    groups = {}
    for row in rows:
        groups.setdefault(row["added"][:7]+".jsonl", []).append(row)
    files = {"issues.json":encode(issues),"coverage.json":encode(dict(meta=meta, checkpoints=checks))}
    for name, items in groups.items():
        files[name] = b"".join(map(encode, items))
    sums = {}
    for name, data in files.items():
        sums[name] = hashlib.sha256(data).hexdigest()
        (path/name).write_bytes(data)
    (path/"manifest.json").write_bytes(encode(dict(schema=1, files=sums, count=len(rows))))


def read_archive(path):
    manifest = json.loads((path/"manifest.json").read_bytes())
    if manifest["schema"] != 1 or manifest["count"] < 1:
        raise ValueError("archive version")
    files, rows = {}, []
    for name, signature in manifest["files"].items():
        if name not in ("issues.json","coverage.json") and not re.fullmatch(r"\d{4}-\d{2}\.jsonl",name):
            raise ValueError("invalid archive name")
        data = (path/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != signature:
            raise ValueError("archive checksum")
        if name.endswith(".jsonl"):
            rows.extend(map(json.loads, data.splitlines()))
        else:
            files[name] = json.loads(data)
    if not len(rows) == len({r["id"] for r in rows}) == manifest["count"]:
        raise ValueError("archive identities")
    validate_rows(rows)
    ids = {row["id"] for row in rows}
    seen = set()
    for item in files["issues.json"]:
        if (item["day"],item["revision"]) in seen or any(
                set(keys)-ids for keys in item["groups"].values()):
            raise ValueError("issue reference")
        seen.add((item["day"],item["revision"]))
    return rows, files["issues.json"], files["coverage.json"]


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
                       (x["id"], x["kind"], x["first_seen_at"], x["first_seen_at"], json.dumps(raw)))
            for key in identity(x)[0]:
                db.execute("INSERT INTO aliases VALUES(?,?)",(x["kind"]+":"+key,x["id"]))
        for i in issues:
            db.execute("INSERT INTO issues VALUES(?,?,?)",(i["day"],i["revision"],json.dumps(i)))
        db.executemany("INSERT INTO checkpoints VALUES(?,?,?,?)",coverage["checkpoints"])
        meta = coverage["meta"]
        db.execute("INSERT INTO runs VALUES(?,?,?)",("restored",meta["stamp"],json.dumps(meta["health"])))


def publish(root=ROOT, persist=False):
    rules = load_rules(root)
    rules["sources"]["sources"].update(rules["sources"].get("daily_feeds",{}))
    rules["sources"]["sources"].update(rules["sources"].get("extensions",{}))
    folder = root/"data"
    path = folder/"paperfathom.sqlite3"
    if not path.exists():
        raise ValueError("missing catalog")
    with closing(connect(path)) as db, db:
        latest = db.execute("SELECT stamp,health FROM runs ORDER BY stamp DESC,rowid DESC LIMIT 1").fetchone()
        if not latest:
            raise ValueError("run update before publishing")
        stamp, health = latest[0], json.loads(latest[1])
        if not any(h["statuses"].get("ok") for h in health.values()):
            raise ValueError("no healthy sources")
        # A feed-only recovery preserves the actual timestamp of each paper source.
        for timestamp, payload in db.execute("SELECT stamp,health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for name, value in json.loads(payload).items():
                health.setdefault(name,value).setdefault("checked_at",timestamp)
            if set(health) >= set(rules["sources"]["sources"]):
                break
        rows = [public_row(json.loads(payload),rules)
                for payload, in db.execute("SELECT payload FROM entries ORDER BY id")]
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
        selected = {}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='readings'").fetchone():
            selected = {k:json.loads(v) for k,v in db.execute("SELECT id,labels FROM readings ORDER BY rowid")}
        for row in rows:
            if row["kind"]=="paper":
                refine(row,rules)
                words = cues(row,rules)
                preferred = [k for k in selected.get(row["id"],[]) if k in words]
                row["clues"] = {k:words[k] for k in dict.fromkeys(preferred+list(words))}
                row["question"] = question(row)
                row["guide"] = title_guide(row,translations)
                row["guided"] = preferred
        reports = group([r for r in rows if r["kind"] == "news"], stamp,
                        rules["scoring"].get("event_attention"))
        for report in reports:
            db.execute("INSERT OR IGNORE INTO heat VALUES(?,?,?)",
                       (report["event"],stamp,json.dumps(report["heat"])))
        for row in rows:
            if row["kind"]=="paper":
                row["assessment"] = {
                    "evidence": row["evidence"], "grade":"U",
                    "relevance": "title" if row["focus"] else "candidate",
                    "reproducibility": "repository" if row.get("repository") else None,
                    "community": None, "transfer": None,
                }
        issue(db, rows, stamp)
        revisions = [json.loads(x[0]) for x in db.execute("SELECT payload FROM issues ORDER BY day,revision")]
        issues = list(reversed(list({x["day"]:x for x in revisions}.values())))
        checks = db.execute("SELECT * FROM checkpoints ORDER BY source,topic").fetchall()
        meta = dict(stamp=stamp, day=local(stamp), health=health, gaps=sum(len(json.loads(x[3])) for x in checks))
        catalog = dict(meta=meta, rows=rows, issues=issues, version=(root/"VERSION").read_text().strip(),
                       sources={k:v["label"] for k,v in rules["sources"]["sources"].items()},
                       axes={k:d["values"] for k,d in rules["taxonomy"]["dimensions"].items() if k in "AB"},
                       topics={k:v[0] for k,v in rules["watchlist"]["topics"].items()})
        validate_rows(rows)
        site = root/"site"
        site.mkdir(exist_ok=True)
        expected = set(ASSETS) | {"catalog.json","rss.xml"}
        if set(f.name for f in site.iterdir()) - expected:
            raise ValueError("unexpected deployment files")
        for asset in ASSETS:
            inspect_text((root/"web"/asset).read_text("utf8"))
            shutil.copyfile(root/"web"/asset, site/asset)
        (site/"catalog.json").write_bytes(encode(catalog))
        (site/"rss.xml").write_bytes(feed(issues,{x["id"]:x for x in rows}))
        ET.parse(site/"rss.xml")
        if persist:
            target = folder/"public"
            if (target/"manifest.json").exists():
                prior, history, _ = read_archive(target)
                if {x["id"] for x in prior}-{x["id"] for x in rows} or any(i not in revisions for i in history):
                    raise ValueError("archive regression")
            archive(target, rows, revisions, checks, meta)
            read_archive(target)
    print("published", len(rows), "records", len(issues), "issues", len(revisions), "revisions",meta["gaps"],"gaps")
