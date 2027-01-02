"""Transactional catalog upgrades, change log and bounded catch-up queue."""
import json
from datetime import date, datetime, timedelta, timezone
import hashlib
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


def subtract(window, left, right):
    """Subtract whole calendar days only. An unrelated page cursor is never transferred."""
    a,b,offset = window
    if a > b or offset < 0:
        raise ValueError("invalid checkpoint")
    if left > b or right < a:
        return [window]
    parts = []
    if a < left:
        parts.append([a,str(date.fromisoformat(left)-timedelta(days=1)),0])
    if right < b:
        parts.append([str(date.fromisoformat(right)+timedelta(days=1)),b,0])
    return parts


def compact(windows):
    # Preserve the most advanced page of each exact interval, then fill uncovered days.
    if any(a>b or o<0 for a,b,o in windows):
        raise ValueError("invalid checkpoint")
    result = []
    for window in sorted(windows,key=lambda x:(-x[2],(date.fromisoformat(x[1])-date.fromisoformat(x[0])).days)):
        parts = [window]
        for a,b,_ in result:
            parts = [piece for w in parts for piece in subtract(w,a,b)]
        result.extend(parts)
    return sorted(result,key=lambda w:next(i for i,(a,b,_) in enumerate(windows) if a<=w[0]<=w[1]<=b))


def receipt_time(value):
    return datetime.fromisoformat(value.replace("Z","+00:00"))


def page_chain(scan, prior, stamp):
    """Join only contiguous, matching pages from a persistent single-day query."""
    if (scan.get("source") not in ("arxiv","hf","pubmed","epmc") or scan.get("status")!="ok"
            or scan.get("deferred") or scan["start"]!=scan["end"]):
        return None
    offset=scan.get("offset",0)
    count=scan.get("returned",0)
    total=scan.get("total")
    query=hashlib.sha256((scan.get("query") or scan["source"]).encode()).hexdigest()
    when=scan.get("completed_at") or stamp
    chain=prior.get("page_chain") if offset else None
    if offset and (not chain or chain["through"]!=offset or chain["query_key"]!=query
                   or chain["total"]!=total or prior["window"]!=[scan["start"],scan["end"],offset]
                   or receipt_time(chain["last_at"])>receipt_time(when)):
        return None
    if total is not None and (offset+count>total or not scan["limited"] and offset+count!=total):
        return None
    if not scan.get("calls") or (not count and scan["limited"]):
        return None
    chain=chain or dict(first_at=when,requests=0,runs=0)
    return dict(query_key=query,first_at=chain["first_at"],last_at=when,through=offset+count,
                requests=chain["requests"]+len(scan["calls"]),runs=chain["runs"]+1,total=total)


def remember(db, meta):
    before = pending(db)
    previous = {}
    for h, in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
        for s,state in json.loads(h).items():
            previous.setdefault(s,state)
        if set(previous)>=set(meta["health"]):
            break

    for a in meta["audits"]:
        key = (a["source"], a.get("topic") or "")
        old = db.execute("SELECT last_ok,pending FROM checkpoints WHERE source=? AND topic=?", key).fetchone()
        last, queue = (old[0], json.loads(old[1])) if old else (None, [])
        queue = compact(queue)
        if a.get("deferred"):
            if a.get("resume"):
                continue
        if a.get("resume"):
            exact = [a["start"],a["end"],a.get("offset",0)]
            if exact in queue:
                queue.remove(exact)
                # A successful tail cannot retire a dated gap if the provider's
                # total or query changed between runs, or the prefix is missing.
                if (key[0] in ("hf","arxiv","epmc","pubmed") and exact[0]==exact[1]
                        and exact[2] and a["status"]=="ok" and not a.get("error")
                        and (a.get("returned") or not a["limited"])):
                    saved=next((x for x in previous.get(key[0],{}).get("queue",[])
                                if x["topic"]==key[1] and x["window"]==exact),{})
                    if not page_chain(a,saved,meta["collected_at"]):
                        a.update(limited=True,error="unproven_prefix")
        if a["status"]=="ok" and not a["limited"] and (not a.get("offset") or a.get("walk")=="cursor"):
            queue = [w for gap in queue for w in subtract(gap,a["start"],a["end"])]
        if a["status"] == "ok" and not a["limited"]:
            last = max(last or "", a["end"])
        if (a.get("query") or a["source"]=="hf") and (a["limited"] or a["status"] != "ok"):
            start, end = a["start"], a["end"]
            offset = a.get("offset", 0) + (a["returned"] if a["status"]=="ok" else 0)
            if a["source"] in ("pubmed","hf","arxiv","epmc") and a.get("error") in (
                    "total_changed","repeated_page","unproven_prefix"):
                # Replay an unstable list from its dated boundary without closing the checkpoint.
                offset=0
            if a.get("walk")=="cursor":
                offset=max(a.get("offset",0),a.get("position",0))
            if start != end and a["limited"]:
                left, right = date.fromisoformat(start), date.fromisoformat(end)
                mid = left + (right-left)//2
                gaps = [[start, str(mid), 0], [str(mid+timedelta(days=1)), end, 0]]
            else:
                gaps = [[start, end, offset]]
            queue = compact(queue + gaps)
        db.execute("INSERT OR REPLACE INTO checkpoints VALUES(?,?,?,?)",
                   (*key, last, json.dumps(queue)))

    backlog = pending(db)
    for source, status in meta["health"].items():
        keys = lambda p: {(t,*w) for (s,t),q in p.items() if source==s for w in q}
        old, new = keys(before), keys(backlog)
        for key in ("primary_at","index_check"):
            if previous.get(source,{}).get(key):
                status.setdefault(key,previous[source][key])
        history = {(x["topic"], *x["window"]):x for x in previous.get(source,{}).get("queue",[])}
        queue = []
        for key in sorted(new):
            topic,left,right,cursor = key
            attempted = [a for a in meta["audits"] if a["source"] == source and
                         (a.get("topic") or "") == topic and a["start"] <= left <= right <= a["end"]
                         and not a.get("deferred") and (a.get("resume") or key not in old
                              or (a["start"]==left and a["end"]==right and a.get("offset",0)==cursor))]
            prior = history.get(key) or next((v for (t,a,b,o),v in history.items()
                                              if t==topic and a<=left<=right<=b),{})
            scan = attempted[-1] if attempted else {}
            reason = scan.get("error") or ("pagination" if scan.get("limited") else prior.get("reason","unknown"))
            inherited = any(t==topic and a<=left<=right<=b for t,a,b,o in old)
            failures=prior.get("errors",0)+int(bool(scan) and scan["status"]!="ok")
            retry=prior.get("retry")
            if scan:
                retry=None
                if reason not in ("pagination","budget"):
                    wait=max([c.get("retry_after",0) for c in scan.get("calls",[])]+[min(21600,150*2**min(8,failures))])
                    deadline=datetime.fromisoformat(meta["collected_at"])+timedelta(seconds=wait)
                    if source=="hf" and reason=="listing_delay" and left==right:
                        # After a rejected future date, wait for its UTC day as well as server backoff.
                        opening=datetime.fromisoformat(left).replace(tzinfo=timezone.utc)
                        deadline=max(deadline,opening)
                    retry=deadline.isoformat()
            queue.append(dict(topic=topic,window=[left,right,cursor],reason=reason,
                              retry=retry,query=scan.get("query") or prior.get("query"),
                              parent=prior.get("parent") or prior.get("window") or [left,right,cursor],
                              since=prior.get("since") if inherited else meta["collected_at"],
                              tried=meta["collected_at"] if scan else prior.get("tried"),
                              errors=failures))
            if cursor and source in ("arxiv","hf","epmc","pubmed"):
                chain=page_chain(scan,prior,meta["collected_at"]) if scan else None
                if not chain and prior.get("window")==[left,right,cursor]:
                    chain=prior.get("page_chain")
                if chain and chain["through"]==cursor:
                    queue[-1]["page_chain"]=chain
            if source=="crossref" and left==right and (parts:=scan.get("partitions",prior.get("partitions"))):
                queue[-1]["partitions"]=parts
        receipts=previous.get(source,{}).get("receipts",[])
        if source in ("arxiv","hf","epmc","pubmed","crossref"):
            scans=[a for a in meta["audits"] if a["source"]==source and not a.get("deferred")]
            checked={(r["topic"],r["start"],r["end"]):r for r in receipts}
            for a in scans:
                if a["status"]!="ok" or a["limited"]:
                    continue
                key=(a.get("topic") or "",a["start"],a["end"])
                observed=a.get("completed_at") or meta["collected_at"]
                if (key in checked and receipt_time(checked[key]["at"])>
                        receipt_time(observed)):
                    continue
                proof={k:a[k] for k in ("offset","returned","total","kept","pages","position","receipt",
                    "query_key","terminal","invalid_records","partitions") if k in a}
                proof.setdefault("query_key",hashlib.sha256((a.get("query") or source).encode()).hexdigest())
                if a.get("offset") and source!="crossref":
                    saved=history.get((*key,a["offset"]),{})
                    chain=page_chain(a,saved,observed)
                    if chain:
                        proof["page_chain"]=chain
                    else:
                        # Do not turn an unverified legacy tail into a full scan.
                        # Preserve a previous independent scan and date the new follow-up.
                        full=checked.get(key,{})
                        if full and not full.get("offset") and full.get("query_key")==proof["query_key"]:
                            full=dict(full,followup=dict(at=observed,offset=a["offset"],
                                      returned=a["returned"],requests=len(a.get("calls",[]))))
                            checked[key]=full
                            continue
                checked[key]=dict(topic=key[0],start=key[1],end=key[2],at=observed,
                                  requests=len(a.get("calls",[])),**proof)
            # Keep venue history independently of the high-frequency rolling checks.
            proofs=sorted(checked.values(),key=lambda item:item["at"])
            status["receipts"]=([r for r in proofs if r["topic"].startswith("target/")][-768:]+
                                [r for r in proofs if not r["topic"].startswith("target/")][-1000:])
            topics={t for src,t in db.execute("SELECT source,topic FROM checkpoints WHERE source=?",(source,))
                    if not t.startswith(("target/","category/"))}
            # Latest proven date common to all regular queries. A newer partial
            # scan overrides a prior success over the same unresolved interval.
            days={t:set() for t in topics}
            for row in proofs:
                if row["topic"] not in days:
                    continue
                if row.get("offset") and not (row.get("page_chain") or row.get("terminal")):
                    continue
                first,last=map(date.fromisoformat,(row["start"],row["end"]))
                days[row["topic"]].update(first+timedelta(days=i) for i in range((last-first).days+1))
            for t,left,right,_ in new:
                if t in days:
                    days[t]={d for d in days[t] if not left<=str(d)<=right}
            common=set.intersection(*days.values()) if days else set()
            status["last_complete"]=str(max(common)) if common else None
            status["topic_through"]={t:str(max(days[t])) if days[t] else None for t in sorted(days)}
        if status.get("ingestion_mode") in ("backfill","recovery") and status.get("feed_url"):
            old_feed=previous.get(source,{})
            status["prior_poll"]=old_feed.get("prior_poll") or {
                k:old_feed[k] for k in ("last_success","last_parsed","last_attempt_at","checked_at","latest_add")
                if k in old_feed}
            status["history_check"]=dict(at=status.get("checked_at"),raw=status.get("parsed_count"),
                earliest=status.get("earliest_visible"),latest=status.get("latest_content"),
                range_count=status.get("returned"),added=status.get("added"),coverage="feed slice")
        status.update(gaps=len(new), queue=queue, created=len(new-old), retired=len(old-new),
                      resumed=sum(1 for a in meta["audits"] if a["source"]==source and a.get("resume")
                                  and a["status"]=="ok" and not a["limited"]))
    db.execute("INSERT INTO runs VALUES(?,?,?)", (meta["batch"], meta["collected_at"],
                                                  json.dumps(meta["health"])))


def diagnostics(db, source, scans, stamp, batch):
    old = next((h[source] for p, in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC")
                if source in (h := json.loads(p))), {})
    calls = [c for a in scans for c in a["calls"]]
    checked = max((a.get("completed_at", stamp) for a in scans if not a.get("deferred")),default=stamp)
    errors = Counter(a.get("error","incomplete") for a in scans if a["status"] not in ("ok","unchanged") and not a.get("deferred"))
    ok = [a for a in scans if a["status"] in ("ok","unchanged")]
    previous = old.get("last_success") or (old.get("checked_at") if old.get("statuses",{}).get("ok") else None)
    streak = 0 if ok else old.get("failures",int(bool(old.get("statuses",{}).get("failed"))))+1
    # Count each position once across repeated topic matches.
    linked = Counter(uid for uid,p in db.execute("SELECT id,provenance FROM observations WHERE batch=?", (batch,))
                     if uid and json.loads(p)["source"]==source)
    stats = [json.loads(db.execute("SELECT payload FROM entries WHERE id=?",(uid,)).fetchone()[0]) for uid in linked]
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
    parsed=[a for a in scans if a["status"]=="ok"]
    latest=max([a.get("latest") or "" for a in scans]+[old.get("latest_content") or ""])
    hits=sum(linked.values())
    raw=sum(a["returned"] for a in scans)
    return dict(last_parsed=checked if parsed else old.get("last_parsed"),
                latest_content=latest or None,latest_add=stamp if added else old.get("latest_add"),
                last_count=raw if parsed else old.get("last_count"),
                zero_streak=(0 if raw else old.get("zero_streak",0)+int(bool(parsed))),
                repeat_rate=round(1-len(linked)/hits,4) if hits else None,
                relevant_rate=round(sum(a.get("kept",0) for a in scans)/raw,4) if raw else None,
                parse_errors=sum(a.get("error")=="parse" for a in scans),
                rejected=dict(sum((Counter(a.get("rejected",{})) for a in scans),Counter())),
                retry_after=max([c.get("retry_after",0) for c in calls]+[0]),
                identified=dict(linked),checked_at=checked,last_success=max((a.get("completed_at",stamp) for a in ok),default=previous),
                added=added,changed=changed,failures=streak,state=state,errors=errors,limited=limited,
                deferred=sum(bool(a.get("deferred")) for a in scans),next_retry=retry,
                responses=Counter(str(c.get("status",c.get("error","unknown"))) for c in calls))


def pending(db):
    return {(s, t): json.loads(q) for s, t, q in db.execute(
        "SELECT source,topic,pending FROM checkpoints WHERE pending!='[]' ORDER BY source,topic")}
