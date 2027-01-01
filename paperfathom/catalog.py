"""Conservative exact identifier joins; local SQLite preserves discovery time."""
import hashlib
import json
import re
import sqlite3
from urllib.parse import unquote, urlsplit, urlunsplit

from .classifier import classify, normalized
from .tracker import migrate, timeline


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()[:24]


def doi_key(raw):
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", "",
                 unquote(raw or "").strip().lower())
    return doi if re.fullmatch(r"10\.\d{4,9}/[^\s]+", doi) else None


def identity(item):
    key = (item.get("arxiv_id") or "").split("/abs/")[-1]
    match = re.fullmatch(r"(\d{4}\.\d{4,5})(v\d+)?", key)
    aid, version = match.groups() if match else (None, None)
    doi = doi_key(item.get("doi"))
    if doi and doi.startswith("10.48550/arxiv."):
        alt = doi.split("arxiv.", 1)[1]
        if re.fullmatch(r"\d{4}\.\d{4,5}", alt) and aid in (None, alt):
            aid = alt
            doi = None
    pmid = item.get("pmid")
    keys = [f"{name}:{value}" for name, value in
            (("arxiv", aid), ("doi", doi), ("pmid", pmid)) if value]
    for name,pattern in (("pmcid",r"PMC[1-9]\d+"),("openalex_id",r"W[1-9]\d+"),
                         ("forum_id",r"[\w-]{5,64}"),("dblp_id",r"(?:conf|journals)/[\w-]+/[\w.-]+")):
        value=item.get(name)
        if isinstance(value,str) and re.fullmatch(pattern,value):
            keys.append(f"{name}:{value}")
    if not keys:
        url = urlsplit(item["url"])
        keys = ["url:" + urlunsplit((url.scheme, url.netloc.lower(), url.path.rstrip("/"),
                                     url.query, ""))]
    return keys, version


def counterpart_review(rows):
    """Link title collisions for review, without changing any public identity."""
    groups={}
    for r in rows:
        if r["kind"]=="paper":
            r["quality"].pop("counterparts",None)
            groups.setdefault(normalized(r["title"]),[]).append(r)
    for title,group in groups.items():
        if not title or len(group)<2:
            continue
        for r in group:
            matches={}
            for s in sorted(group,key=lambda x:x["id"]):
                if r is s or len(matches)>=5:
                    continue
                fields=[]
                for k in ("authors","venue_code","venue_year","index_hash"):
                    if r.get(k) and r[k]==s.get(k):
                        fields.append(k)
                matches[s["id"]]=fields
            r["quality"]["counterparts"]=matches


def connect(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS entries(
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, first_seen TEXT NOT NULL,
        last_seen TEXT NOT NULL, payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS aliases(
        alias TEXT PRIMARY KEY, id TEXT NOT NULL REFERENCES entries(id));
    CREATE INDEX IF NOT EXISTS alias_entry ON aliases(id);
    """)
    migrate(db)
    return db


def register(db, item, now):
    keys, version = identity(item)
    kind = item.get("kind", "paper")
    aliases = [kind + ":" + key for key in keys]
    ids = {row[0] for alias in aliases
           for row in db.execute("SELECT id FROM aliases WHERE alias=?", (alias,))}
    if len(ids) > 1:
        return None
    uid = next(iter(ids), kind + "-" + digest(aliases[0]))
    known = dict(db.execute("SELECT alias, id FROM aliases WHERE id=?", (uid,)))
    by_type = {}
    for alias in [*known, *aliases]:
        name, value = alias.split(":", 2)[1:]
        if by_type.setdefault(name, value) != value:
            return None
    db.execute("INSERT OR IGNORE INTO entries VALUES (?,?,?,?,?)", (uid, kind, now, now, "{}"))
    db.executemany("INSERT OR IGNORE INTO aliases VALUES (?,?)", [(alias, uid) for alias in aliases])
    first = db.execute("SELECT first_seen FROM entries WHERE id=?", (uid,)).fetchone()[0]
    return uid, first, by_type, version


def consolidate(db, selected, now, rules, batch=None):
    history = {}
    saved = set()
    records, conflicts = {}, []
    for item, label, audit_id in selected:
        resolved = register(db, item, now)
        pos = item.get("_position")
        if batch and pos and (audit_id, pos) not in saved:
            saved.add((audit_id, pos))
            keys = identity(item)[0]
            uid = resolved[0] if resolved else None
            evidence = dict(source=item["source"], topic=label, identifiers=keys,
                            page=item.get("_page"), requested=item.get("_at"),
                            fingerprint=digest(item["title"] + item["url"]),
                            reason="conflicting identifiers" if not uid else
                            "exact " + keys[0].split(":")[0] if uid in records or resolved[1] != now
                            else "first observation")
            db.execute("INSERT INTO observations VALUES(?,?,?,?,?)",
                       (batch, audit_id, pos, uid, json.dumps(evidence)))
        if not resolved:
            conflicts.append({"url": item["url"], "audit": audit_id, "topic": label})
            continue
        uid, first, keys, version = resolved
        if not version and item["source"] in ("biorxiv","medrxiv") and re.fullmatch(r"v[1-9]\d*",item.get("version","")):
            version=item["version"]
        news = item.get("kind") == "news"
        if uid not in history:
            old = json.loads(db.execute("SELECT payload FROM entries WHERE id=?", (uid,)).fetchone()[0])
            history[uid] = old
            if old:
                records[uid] = dict(old, collected_at=now, matched_topics=[], observations=[])
        row = records.setdefault(uid, dict(id=uid, first_seen_at=first, collected_at=now,
                                           matched_topics=[], observations=[]))
        if label and label not in row["matched_topics"]:
            row["matched_topics"].append(label)
        evidence = dict(source=item["source"], url=item["url"], audit=audit_id, version=version,
                        doi=doi_key(item.get("doi")), arxiv_id=item.get("arxiv_id"),
                        pmid=item.get("pmid"), title=item["title"],
                        version_at=item.get("version_at"), first_public_at=item.get("first_public_at"),
                        listed_at=item.get("listed_at"), published_at=item.get("published_at"))
        if evidence not in row["observations"]:
            row["observations"].append(evidence)
        if news:
            mode=item.get("ingestion_mode","incremental")
            if mode not in ("live","incremental","backfill","recovery"):
                raise ValueError("unknown ingestion mode")
            # A replay can restore evidence, never retime or relabel an existing report.
            if history[uid] and mode in ("backfill","recovery"):
                if item.get("abstract"):
                    row["abstract"]=item["abstract"]
                evidence["replay"]=True
                continue
            previous_mode=row.get("ingestion_mode")
            original_backfill=row.get("backfill")
            previous_date=row.get("published_at")
            row.update({k:v for k,v in item.items() if not k.startswith("_") and
                        k not in ("id","first_seen_at","collected_at","observations","matched_topics","event","reports")})
            row["ingestion_mode"]=previous_mode or mode
            if row["ingestion_mode"] in ("recovery","backfill"):
                row["backfill"]=True
            if previous_date:
                row["published_at"]=previous_date
                if original_backfill is None:
                    row.pop("backfill",None)
                else:
                    row["backfill"]=original_backfill
            continue
        # Prefer the newest explicit arXiv version; keep alternate observations.
        newer = version and (not row.get("version") or int(version[1:]) > int(row["version"][1:]))
        for k in ("title", "abstract", "first_public_at", "version_at", "published_at",
                  "online_at","issue_at","volume","issue","platform","pmcid","openalex_id","forum_id","dblp_id","pdf", "authors", "index_hash", "venue", "publisher", "issn", "url", "repository", "institutions", "type"):
            if k in ("venue","type","issn","publisher","published_at") and item.get(k) and item.get("published_at") and item.get("venue"):
                row[k] = item[k]
            elif k not in row or not row[k] or (newer and item.get(k) and k != "first_public_at"):
                row[k] = item.get(k) or row.get(k)
        if item.get("directory_proof") and not row.get("verification"):
            row["verification"]=item["directory_proof"]
        if item.get("updates"):
            row["updates"] = item["updates"]
        if newer:
            # An older runner may still have a private abstract in its SQLite row.
            # A version-only observation cannot authorize that text for the new edition.
            if not item.get("abstract") and (row.get("version") or "hf" in row.get("sources",[])):
                row.pop("abstract",None)
            row["version"] = version
        row.setdefault("version", None)
        # Directory membership establishes identity. It cannot stand in for an abstract.
        support=row.get("abstract") or row.get("index_hash") or (row.get("verification") or {}).get("abstract_source")
        row.update(doi=keys.get("doi"), arxiv_id=keys.get("arxiv"), pmid=keys.get("pmid"),
                   kind="paper", evidence="E1" if support else "E0", grade="U",
                   last_substantive_update=row.get("last_substantive_update"), publication_status=None)
    for row in records.values():
        previous = history[row["id"]]
        if not (previous.get("_restored") and row.get("kind")=="news" and
                all(v.get("replay") for v in row["observations"])):
            row.pop("_restored", None)
        if previous.get("evidence") == "E1" and not row.get("abstract"):
            row["evidence"] = "E1"
            row["preserve_labels"] = True
        row["sources"] = sorted(set(previous.get("sources", [])) |
                                {v["source"] for x in (previous, row) for v in x.get("observations", [])})
        timeline(db, row, previous)
        if not row.get("preserve_labels") or row.get("abstract"):
            row.pop("preserve_labels", None)
            row.update(classify(row, rules) or {})
        db.execute("UPDATE entries SET payload=?,last_seen=? WHERE id=?",
                   (json.dumps(row, ensure_ascii=False), now, row["id"]))
    return list(records.values()), conflicts
