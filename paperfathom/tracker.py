"""Transactional catalog upgrades, change log and bounded catch-up queue."""
import json
from datetime import date, datetime, timedelta
from collections import Counter

DDL = """
CREATE TABLE IF NOT EXISTS migrations(version INTEGER PRIMARY KEY, applied TEXT);
CREATE TABLE IF NOT EXISTS runs(batch TEXT PRIMARY KEY, stamp TEXT, health TEXT);
CREATE TABLE IF NOT EXISTS lifecycle(
 id TEXT REFERENCES entries(id), event TEXT, detail TEXT, stamp TEXT,
 PRIMARY KEY(id,event,detail));
CREATE TABLE IF NOT EXISTS observations(
 batch TEXT, audit INTEGER, position INTEGER, id TEXT REFERENCES entries(id),
 provenance TEXT NOT NULL, PRIMARY KEY(batch,audit,position));
CREATE TABLE IF NOT EXISTS checkpoints(
 source TEXT, topic TEXT, last_ok TEXT, pending TEXT, PRIMARY KEY(source,topic));
CREATE TABLE IF NOT EXISTS issues(
 day TEXT, revision INTEGER, payload TEXT, PRIMARY KEY(day,revision));
CREATE TABLE IF NOT EXISTS heat(
 id TEXT, stamp TEXT, payload TEXT, PRIMARY KEY(id,stamp));
"""


def migrate(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 2:
        return
    if version > 2:
        raise ValueError("unsupported schema")
    with db:
        db.execute("BEGIN IMMEDIATE")
        count = db.execute("SELECT count(*) FROM entries").fetchone()
        for statement in DDL.strip().strip(";").split(";"):
            db.execute(statement)
        for uid, payload in db.execute("SELECT id,payload FROM entries"):
            row = json.loads(payload)
            if row.get("id") != uid:
                raise ValueError("invalid identity")
            timeline(db, row, {})
        if (db.execute("SELECT count(*) FROM entries").fetchone() != count
                or db.execute("PRAGMA foreign_key_check").fetchone()
                or db.execute("PRAGMA integrity_check").fetchone() != ("ok",)):
            raise ValueError("migration integrity")
        db.execute("INSERT INTO migrations VALUES(2,CURRENT_TIMESTAMP)")
        db.execute("PRAGMA user_version=2")


def timeline(db, row, previous):
    def record(event, detail, when):
        if when and detail:
            db.execute("INSERT OR IGNORE INTO lifecycle VALUES(?,?,?,?)",
                       (row["id"], event, detail, when))
    record("indexed", row["id"], row["first_seen_at"])
    record("public", row.get("arxiv_id"), row.get("first_public_at"))
    record("version", row.get("version"), row.get("version_at") or row.get("collected_at"))
    record("publication", row.get("venue"), row.get("published_at"))
    record("resource_seen", row.get("repository"), row.get("collected_at"))
    if previous and ((row.get("version") and previous.get("version") and
                      row["version"] != previous["version"])
                     or (row.get("repository") and not previous.get("repository"))
                     or (row.get("published_at") and not previous.get("published_at"))):
        row["last_substantive_update"] = row["collected_at"]


def remember(db, meta):
    for a in meta["audits"]:
        key = (a["source"], a.get("topic") or "")
        old = db.execute("SELECT last_ok,pending FROM checkpoints WHERE source=? AND topic=?", key).fetchone()
        last, queue = (old[0], json.loads(old[1])) if old else (None, [])
        if a.get("resume"):
            exact = [a["start"],a["end"],a.get("offset",0)]
            if exact in queue:
                queue.remove(exact)
        if a["status"]=="ok" and not a["limited"] and not a.get("offset"):
            queue = [gap for gap in queue if not (a["start"] <= gap[0] <= gap[1] <= a["end"])]
        if a["status"] == "ok":
            last = max(last or "", a["end"])
        if (a.get("query") or a["source"]=="hf") and (a["limited"] or a["status"] != "ok"):
            start, end = a["start"], a["end"]
            offset = a.get("offset", 0) + a["returned"]
            if start != end and a["limited"]:
                left, right = date.fromisoformat(start), date.fromisoformat(end)
                mid = left + (right-left)//2
                gaps = [[start, str(mid), 0], [str(mid+timedelta(days=1)), end, 0]]
            else:
                gaps = [[start, end, offset]]
            for gap in gaps:
                # Preserve cursors on single days; avoid nesting a new query inside a pending one.
                if any(left <= gap[0] and gap[1] <= right and cursor == 0
                       for left,right,cursor in queue):
                    continue
                if gap not in queue:
                    queue.append(gap)
        db.execute("INSERT OR REPLACE INTO checkpoints VALUES(?,?,?,?)",
                   (*key, last, json.dumps(queue)))

    backlog = pending(db)
    for source, status in meta["health"].items():
        status["gaps"] = sum(len(q) for (s,t), q in backlog.items() if s == source)
    db.execute("INSERT INTO runs VALUES(?,?,?)", (meta["batch"], meta["collected_at"],
                                                  json.dumps(meta["health"])))


def diagnostics(db, source, scans, stamp, batch):
    old = next((h[source] for p, in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC")
                if source in (h := json.loads(p))), {})
    calls = [c for a in scans for c in a["calls"]]
    checked = max((a.get("completed_at", stamp) for a in scans if not a.get("deferred")),default=stamp)
    errors = Counter(a.get("error","incomplete") for a in scans if a["status"]!="ok" and not a.get("deferred"))
    ok = [a for a in scans if a["status"]=="ok"]
    previous = old.get("last_success") or (old.get("checked_at") if old.get("statuses",{}).get("ok") else None)
    streak = 0 if ok else old.get("failures",int(bool(old.get("statuses",{}).get("failed"))))+1
    ids = {uid for uid,p in db.execute("SELECT id,provenance FROM observations WHERE batch=?", (batch,))
           if uid and json.loads(p)["source"] == source}
    stats = [json.loads(db.execute("SELECT payload FROM entries WHERE id=?",(uid,)).fetchone()[0]) for uid in ids]
    added = sum(x["first_seen_at"]==stamp for x in stats)
    changed = sum(x["first_seen_at"]!=stamp and x.get("last_substantive_update")==stamp for x in stats)
    limited = sum(bool(a["limited"]) for a in scans)
    reason = next(iter(errors), None)
    if ok:
        state = ("partial" if len(ok)<len(scans) or limited else "normal" if added or changed
                 else "unchanged" if any(a["returned"] for a in scans) else "empty")
    else:
        state = ("review" if streak>=7 else "prolonged" if streak>=4 else
                 {"listing_delay":"delayed","budget":"delayed","throttled":"throttled",
                  "denied":"review","configuration":"configuration","parse":"parse"}.get(reason,"unavailable"))
    delay = max([c.get("retry_after",0) for c in calls]+[min(86400,1800*2**min(streak,6))])
    retry = (datetime.fromisoformat(stamp)+timedelta(seconds=delay)).isoformat() if errors or limited else None
    return dict(checked_at=checked,last_success=max((a.get("completed_at",stamp) for a in ok),default=previous),
                added=added,changed=changed,failures=streak,state=state,errors=errors,limited=limited,
                deferred=sum(bool(a.get("deferred")) for a in scans),next_retry=retry,
                responses=Counter(str(c.get("status",c.get("error","unknown"))) for c in calls))


def pending(db):
    return {(s, t): json.loads(q) for s, t, q in db.execute(
        "SELECT source,topic,pending FROM checkpoints WHERE pending!='[]' ORDER BY source,topic")}
