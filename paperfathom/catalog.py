"""Conservative exact identifier joins; local SQLite preserves discovery time."""
import hashlib
import json
import re
import sqlite3
from urllib.parse import unquote, urlsplit, urlunsplit

from .classifier import classify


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
    if not keys:
        url = urlsplit(item["url"])
        keys = ["url:" + urlunsplit((url.scheme, url.netloc.lower(), url.path.rstrip("/"),
                                     url.query, ""))]
    return keys, version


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


def consolidate(db, selected, now, rules):
    records, conflicts = {}, []
    for item, label, audit_id in selected:
        resolved = register(db, item, now)
        if not resolved:
            conflicts.append({"url": item["url"], "audit": audit_id, "topic": label})
            continue
        uid, first, keys, version = resolved
        news = item.get("kind") == "news"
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
            row.update(item)
            continue
        # Prefer the newest explicit arXiv version; keep alternate observations.
        newer = version and (not row.get("version") or int(version[1:]) > int(row["version"][1:]))
        for k in ("title", "abstract", "first_public_at", "version_at", "published_at",
                  "pdf", "authors", "venue", "url", "repository"):
            if k not in row or not row[k] or (newer and item.get(k)):
                row[k] = item.get(k) or row.get(k)
        if newer:
            row["version"] = version
        row.setdefault("version", None)
        row.update(doi=keys.get("doi"), arxiv_id=keys.get("arxiv"), pmid=keys.get("pmid"),
                   kind="paper", evidence="E1" if row["abstract"] else "E0", grade="U",
                   last_substantive_update=None, publication_status=None)
    for row in records.values():
        row.update(classify(row, rules) or {})
        db.execute("UPDATE entries SET payload=?,last_seen=? WHERE id=?",
                   (json.dumps(row, ensure_ascii=False), now, row["id"]))
    return list(records.values()), conflicts
