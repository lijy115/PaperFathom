"""Evidence for polling and coverage-aware scheduling. No transport or model payloads."""
import json
import os
from contextlib import closing
from datetime import datetime, timedelta, timezone

from .ai import read_checked, write_checked
from .catalog import connect
from .classifier import ROOT, load_rules
from .digest import CN
from .health import CORE, due
from .news import instant


def plan(meta, specs, at, slot):
    """A cron string is a trigger, not proof that an earlier slot was served."""
    health=meta["health"]
    local=at.astimezone(CN)
    primary=local.replace(hour=6,minute=17,second=0,microsecond=0)
    if local<primary:
        primary-=timedelta(days=1)
    def overdue(key, minutes):
        h=health.get(key,{})
        return (not h.get("next_retry") or instant(h["next_retry"])<=at) and (
            h.get("ingestion_mode") in ("backfill","recovery") or
            not h.get("last_success") or at-instant(h["last_success"])>=timedelta(minutes=minutes))
    main=max((instant(health[k]["primary_at"]) for k in CORE if health.get(k,{}).get("primary_at")),default=None)
    if not main:
        checks=[instant(health[k]["last_success"]) for k in CORE if health.get(k,{}).get("last_success")]
        main=min(checks) if len(checks)==len(CORE) else None
    missing=not main or main<primary
    pending=due(health,at,True)
    is_paper=slot.startswith("17 ")
    full=slot.startswith("41 ")
    light=slot.startswith("11 ")
    tiers={1:35,2:70}
    expired=[k for k,v in specs.items() if v["kind"]=="news" and v.get("enabled",True)
             and overdue(k,tiers.get(v.get("priority",2),70))]
    older=[k for k in pending if not health.get(k,{}).get("checked_at")
           or at-instant(health[k]["checked_at"])>=timedelta(minutes=50)]
    extra=any(k in health and (overdue(k,1440) or (health[k].get("gaps") and overdue(k,30)))
              for k in ("biorxiv","medrxiv"))
    papers="none"
    if missing:
        papers="primary"
    elif pending and (is_paper or older):
        papers="retry"
    elif (is_paper or any(overdue(k,360) for k in CORE)) and due(health,at):
        papers="delta"
    news=("none" if papers=="primary" else "full" if full or any(
        specs[k].get("priority",2)!=1 for k in expired) else "light" if light or expired else "none")
    daily=meta.get("tasks",{}).get("daily",{})
    digest=(daily.get("status") in ("failed","unknown","waiting") or
            not daily.get("finished_at") or instant(daily["finished_at"])<primary)
    return dict(papers=papers,news=news,editions=papers=="primary" or extra,
                digest=digest,overdue=len(expired),pending=len(pending),
                market_due=sum(bool(specs[k].get("market")) for k in expired))


def sample(health, run, mode="incremental", planned=None):
    """Count attempted requests separately from success, 304 and zero kept."""
    feeds={k:h for k,h in health.items() if h.get("feed_url")}
    attempted=[h for h in feeds.values() if h.get("requests")]
    if not attempted:
        return
    passed=[h for h in attempted if h["statuses"].get("ok") or h["statuses"].get("unchanged")]
    unchanged=sum(bool(h["statuses"].get("unchanged")) for h in passed)
    added=sum(h.get("added",0) for h in passed)
    partial=[h for h in attempted if h["statuses"].get("partial") and not h["statuses"].get("ok")]
    failures=len(attempted)-len(passed)-len(partial)
    sampled=passed+partial
    added+=sum(h.get("added",0) for h in partial)
    backfill=sum(h.get("backfilled",0) for h in sampled)
    stamp=max(h["checked_at"] for h in attempted)
    planned=len(feeds) if planned is None else planned
    success_hours=set()
    hours={}
    for h in attempted:
        slot=instant(h["checked_at"]).replace(minute=0,second=0,microsecond=0).isoformat()
        part=hours.setdefault(slot,dict(requested=0,successful=0,unchanged=0,failed=0,partial=0,
                                        added=0,backfilled=0,first=h["checked_at"],last=h["checked_at"]))
        part["requested"]+=1
        part["first"]=min(part["first"],h["checked_at"])
        part["last"]=max(part["last"],h["checked_at"])
        if h["statuses"].get("ok") or h["statuses"].get("unchanged"):
            part["successful"]+=1
            part["unchanged"]+=int(bool(h["statuses"].get("unchanged")))
            # A rolling hour can cut through a UTC clock hour. Retain both
            # observed endpoints, without treating a failed request as a poll.
            part["first_ok"]=min(h["checked_at"],part.get("first_ok",h["checked_at"]))
            part["last_ok"]=max(h["checked_at"],part.get("last_ok",h["checked_at"]))
        elif h["statuses"].get("partial"):
            part["partial"]+=1
        else:
            part["failed"]+=1
            continue
        archived=h.get("backfilled",0)
        part["added"]+=h.get("added",0)-archived
        part["backfilled"]+=archived
    for part in hours.values():
        if part["successful"]:
            success_hours.update((part["first_ok"],part["last_ok"]))
    return dict(at=stamp,run=str(run) if str(run).isdecimal() else None,mode=mode,
                hour=instant(stamp).replace(minute=0,second=0,microsecond=0).isoformat(),
                planned=planned,requested=len(attempted),partially_parsed=len(partial),hours=hours,
                successful=len(passed),unchanged=unchanged,no_additions=sum(not h.get("added") for h in passed),
                failed=failures,added=added-backfill,backfilled=backfill,successful_hours=sorted(success_hours),
                last_ok=max((h["checked_at"] for h in passed),default=None),
                status="failed" if not sampled else "partial" if failures or partial or len(attempted)<planned
                else "added" if added else "unchanged")


def record(root=ROOT):
    folder=root/"data"
    dest=folder/"public/polling.json"
    data=read_checked(dest)
    run=os.getenv("GITHUB_RUN_ID","")
    with closing(connect(folder/"paperfathom.sqlite3")) as db:
        for batch,raw in db.execute("SELECT batch,health FROM runs WHERE batch!='restored' ORDER BY stamp"):
            health=json.loads(raw)
            feeds=[h for h in health.values() if h.get("feed_url")]
            if not feeds:
                continue
            point=sample(health,run,feeds[0].get("ingestion_mode","incremental"),feeds[0].get("planned"))
            if not point:
                continue
            data[batch]=point
            print("Polling receipt",json.dumps(point,sort_keys=True))
    if data:
        cutoff=max(instant(x["at"]) for x in data.values())-timedelta(days=31)
        write_checked(dest,{k:v for k,v in data.items() if instant(v["at"])>=cutoff})


def sampling(meta, prior, folder, specs):
    at=instant(meta["stamp"])
    def recent(value,seconds=90000):
        return value and 0<=(at-instant(value)).total_seconds()<seconds
    hours=set(prior.get("news_hours",[]))
    for name,h in meta["health"].items():
        if (specs.get(name,{}).get("kind")=="news" and h.get("last_success")
                and h.get("ingestion_mode") not in ("backfill","recovery")):
            hours.add(h["last_success"])
    polls=read_checked(folder/"public/polling.json")
    for point in polls.values():
        if point["mode"] not in ("backfill","recovery") and point["successful"] and point.get("last_ok"):
            hours.update(point.get("successful_hours") or [point["last_ok"]])
    meta["news_hours"]=sorted(t for t in hours if recent(t))
    start=at-timedelta(hours=24)
    return 24-len({min(23,int((instant(t)-start).total_seconds()//3600)) for t in hours if start<=instant(t)<=at})


def coverage(meta, reports, rules, missing):
    specs=rules["sources"]
    health=meta["health"]
    feeds={k:h for k,h in health.items() if specs["sources"].get(k,{}).get("kind")=="news"}
    for k,h in feeds.items():
        spec=specs["sources"][k]
        h["enabled"]=spec.get("enabled",True)
        h.pop("hold",None)
        if not h["enabled"] and spec.get("hold"):
            h["hold"]=spec["hold"]
        rows=[r for r in reports if k in r.get("sources",[])]
        h.update(readable=len({r["event"] for r in rows if r.get("eligible")}),
                 pending_briefs=sum(r.get("news_level")=="E0" for r in rows))
    bad=[k for k,h in feeds.items() if h["enabled"] and (h.get("errors") or h.get("failures"))]
    no_sample=[k for k,v in specs["sources"].items() if v["kind"]=="news" and v.get("enabled",True)
               and (k not in feeds or not feeds[k].get("last_success"))]
    queue=health.get("crossref",{}).get("queue",[])
    journals=sum(e["topic"].startswith("target/") and e["topic"].split("/")[1] in rules["watchlist"]["issn"] for e in queue)
    from .bulletin import brief_queue
    material=[brief_queue(r) for r in reports]
    meta["coverage"]=dict(core_windows=meta["gaps"],journal_windows=journals,
        preprint_windows=sum(health.get(k,{}).get("gaps",0) for k in specs["preprints"]),
        directories_pending=sum(not health.get(k,{}).get("directory_complete") for k in specs["directories"]),
        unverified_news=len(no_sample),failed_news=len(bad),failed_markets=sum(bool(specs["sources"][k].get("market")) for k in bad),
        missing_briefs=sum(r.get("news_level")=="E0" for r in reports),
        review_pending=material.count("pending"),review_declined=material.count("declined"),
        review_screened=material.count("screened"),
        missing_hours=missing)


def can_skip(meta, health, stamp, rows, window):
    """A validator cannot hide an earlier contribution expiring or a failed sibling request."""
    from .news import archival
    now=instant(stamp)
    previous=instant(meta["stamp"])
    if (not health or now<previous or now.date()!=previous.date()
            or now.astimezone(CN).date()!=previous.astimezone(CN).date()):
        return False
    for h in health.values():
        status=h.get("statuses",{})
        if (not (status.get("unchanged") or status.get("ok"))
                or any(count and key not in ("ok","unchanged") for key,count in status.items())
                or any(h.get(k) for k in ("added","changed","limited","errors","replay_from"))
                or status.get("ok") and h.get("kept") and not {"added","changed"}<=h.keys()):
            return False
    interval=timedelta(hours=window)
    for row in rows:
        if row.get("kind")!="news" or row.get("heat",{}).get(str(window)) is None or archival(row):
            continue
        if row.get("eligible") and now-instant(row["event_at"])>=interval:
            return False
        # Every independent member carries its event's score. A source may
        # drop out of that score before the most recent real development does.
        if (row.get("published_at") and not (row.get("attribution") or {}).get("copy")
                and previous-interval<instant(row["published_at"])<=now-interval):
            return False
    return True


if __name__=="__main__":
    import sys
    folder=ROOT/"data/public"
    if sys.argv[1]=="poll":
        record()
    elif sys.argv[1]=="plan":
        config=load_rules()["sources"]
        specs=config["sources"]|config["daily_feeds"]|config["extensions"]
        result=plan(json.loads((folder/"coverage.json").read_bytes())["meta"],specs,
                    datetime.now(timezone.utc),os.environ["PF_SLOT"])
        for key,value in result.items():
            print(key+"="+str(value).lower())
    elif sys.argv[1]=="skip":
        with closing(connect(ROOT/"data/paperfathom.sqlite3")) as db:
            stamp,raw=db.execute("SELECT stamp,health FROM runs ORDER BY stamp DESC,rowid DESC LIMIT 1").fetchone()
        rows=(json.loads(line) for file in folder.glob("*.jsonl") for line in file.read_bytes().splitlines())
        meta=json.loads((folder/"coverage.json").read_bytes())["meta"]
        receipt=os.getenv("PF_VERIFIED","").split(",")
        if (len(receipt)==2 and receipt[0].isdecimal() and instant(receipt[1])>=instant(meta["stamp"])
                and (folder/"usage.json").exists() and can_skip(meta,json.loads(raw),stamp,rows,
                    load_rules()["scoring"]["news"]["window_hours"])):
            print("unchanged=true")
    else:
        raise SystemExit("unknown check")
