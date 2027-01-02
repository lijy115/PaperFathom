"""Bounded retries and public health receipts. No transport payloads enter the archive."""
import os
from datetime import datetime, timedelta
from .digest import CN, local

CORE = ("arxiv","crossref","pubmed","epmc","hf")
TASKS = ("papers","news","trending","reading","fulltext","assessment","daily","deployment")


def due(health, now, retry=False):
    """10:17 retries only unfinished work. Later slots also look for same-day deltas."""
    day = now.astimezone(CN).date().isoformat()
    result = {}
    for src in CORE:
        h = health.get(src,{})
        last = h.get("last_success")
        age = now - datetime.fromisoformat(last) if last else timedelta.max
        # Record-level warnings without a transport failure do not indicate rate limiting.
        if set(h.get("errors",{}))-{"incomplete"} and h.get("next_retry") and now < datetime.fromisoformat(h["next_retry"]):
            continue
        if not last or local(last) != day:
            result[src] = "missed"
        elif h.get("gaps") or h.get("state") in ("partial","unavailable","delayed","throttled"):
            result[src] = "retry"
        elif not retry and age >= timedelta(hours=3):
            result[src] = "fresh"
    return result

def transitions(rows, previous, stamp):
    """Observe changes against a verified predecessor. Never infer admission from discovery."""
    from .quality import formal
    for r in rows:
        if r["kind"]!="paper":
            continue
        prior=previous.get(r["id"])
        for name, predicate in (
            ("first_indexed_at", formal),
            ("first_fulltext_at", lambda x:x.get("evidence") in ("E2","E3","E4") or
             bool(x.get("body_check"))),
            ("first_abstract_at",lambda x:x.get("ai",{}).get("basis")=="abstract")):
            if prior and prior.get(name):
                r[name]=prior[name]
            elif stamp and previous and predicate(r) and (not prior or not predicate(prior)):
                r.setdefault(name,stamp)


def bootstrap(folder):
    """Replay only the public manifests since the last pre-incident snapshot, once."""
    import json, subprocess, tempfile
    from pathlib import Path
    from .publisher import read_archive
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=folder,stderr=subprocess.DEVNULL)
    base="ac90145f923b19a478ee6101c6beb3e867addb5a"
    git("merge-base","--is-ancestor",base,"HEAD")
    history=git("log","--reverse","--format=%H",base+"..HEAD","--","manifest.json").decode().splitlines()
    from .static import resources
    previous={}
    counts={}
    projects={}
    successful=None
    for rev in [base,*history]:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            manifest=git("show",rev+":manifest.json")
            (root/"manifest.json").write_bytes(manifest)
            for name in json.loads(manifest)["files"]:
                if Path(name).name!=name:
                    raise ValueError("archive path")
                (root/name).write_bytes(git("show",rev+":"+name))
            rows,_,cov=read_archive(root)
            stamp=git("show","-s","--format=%cI",rev).decode().strip()
            transitions(rows,previous,stamp)
            core={k:v for k,v in cov["meta"]["health"].items() if k in CORE}
            if core:
                finished=max(h["checked_at"] for h in core.values())
                if collection(core,finished,expected=CORE)["status"]=="success":
                    successful=finished
            if previous:
                old_links=resources(previous.values())
                for url,item in resources(rows).items():
                    if url not in old_links:
                        projects.setdefault(item["id"],local(stamp))
                for k,h in cov["meta"]["health"].items():
                    if k in CORE and local(h.get("checked_at"))==local(stamp):
                        counts[k+"@"+h["checked_at"]]=[h.get("returned",0),h.get("kept",0),h.get("added",0)]
            previous={r["id"]:r for r in rows}
    return previous,counts,projects,successful


def publication_day(row):
    """Return only complete, possible dates, never a padded year or month."""
    for value in (row.get("date"),row.get("first_public_at"),row.get("published_at")):
        try:
            day=local(value)
            if len(day)==10 and datetime.fromisoformat(day).date().isoformat()==day:
                return day
        except (ValueError,TypeError):
            pass
    return ""


def historical(value, cutoff):
    # A coarse date qualifies only if the entire period precedes the boundary.
    import calendar
    try:
        if len(value)==4:
            end=value+"-12-31"
        elif len(value)==7:
            y,m=map(int,value.split("-"))
            end=value+"-%02d"%calendar.monthrange(y,m)[1]
        else:
            end=value
        return datetime.strptime(end,"%Y-%m-%d").date().isoformat()<cutoff
    except (TypeError,ValueError):
        return False


def daily_counts(rows, day, health, task, resources, prior):
    from .quality import formal
    papers=[r for r in rows if r["kind"]=="paper"]
    indexed=[r for r in papers if formal(r)]
    cutoff=(datetime.fromisoformat(day)-timedelta(days=7)).date().isoformat()
    def ids(pool, test):
        return sorted(x["id"] for x in pool if test(x))
    candidates=ids(papers,lambda x:x["added"]==day)
    admitted=[x for x in indexed if local(x.get("first_indexed_at"))==day]
    backlog=ids(admitted,lambda x:historical(x.get("date"),cutoff))
    focus=ids(admitted,lambda x:cutoff<=publication_day(x)<=day and
              x.get("level")==4 and x.get("quality",{}).get("second") and not x.get("alerts"))
    recent=(datetime.fromisoformat(day)-timedelta(days=6)).date().isoformat()
    frontier=ids(indexed,lambda r:recent<=publication_day(r)<=day and r["id"] not in backlog)
    versions=ids(indexed,lambda r:local(r.get("version_at"))==day and r.get("version") not in (None,"v1")
                 and publication_day(r)!=day)
    result=dict(frontier=frontier,versions=versions,candidates=candidates,indexed=ids(admitted,lambda x:True),picks=focus,
                backfill=backlog,pending=ids(papers,lambda x:x["id"] in candidates and x.get("level")==1),
                published=ids(indexed,lambda x:x.get("status")=="published" and local(x.get("published_at"))==day),
                changed=ids(indexed,lambda x:x.get("changed")==day),
                fulltext=ids(indexed,lambda x:local(x.get("first_fulltext_at"))==day),
                abstracts=ids(indexed,lambda x:local(x.get("first_abstract_at"))==day),
                resources=sorted(k for k,d in resources.items() if d==day),
                total=len(indexed),status=task["status"],sources=task["source_status"])
    raw={k:v for k,v in prior.get("observations",{}).items() if local(k.split("@")[1])==day}
    matches=dict(prior.get("matches",{})) if prior.get("day")==day else {}
    for k,h in health.items():
        if k not in CORE or local(h.get("checked_at"))!=day:
            continue
        key=k+"@"+h["checked_at"]
        raw.setdefault(key,[h.get("returned",0),h.get("kept",0),h.get("added",0)])
        if "identified" in h:
            matches[key]=h["identified"]
    ids_seen={uid for hits in matches.values() for uid in hits}
    duplicates=sum(sum(hits.values()) for hits in matches.values())-len(ids_seen)
    result.update(matches=matches,duplicates=duplicates if matches else None,complete_audit=bool(raw) and set(matches)==set(raw))
    result.update(observations=raw,raw=sum(v[0] for v in raw.values()) if raw else None,
                  retained=sum(v[1] for v in raw.values()) if raw else None)
    return result


# Preserve the adapter's request budget across all pages.
def fair_windows(jobs, history, end, now):
    """Serve one window per lane, with the least recently attempted lanes first."""
    from collections import defaultdict
    tickets={(x["topic"],*x["window"]):x for x in history}
    lanes=defaultdict(list)
    for job in jobs:
        label,q,lo,hi,n,retry=job
        old=tickets.get((label,str(lo),str(hi),n),{})
        if old.get("retry") and now<datetime.fromisoformat(old["retry"]):
            continue
        lane=("fresh" if not retry else "trouble" if old.get("errors",0)>=3 else
              "journal" if (q or "").startswith("ISSN ") else "conference" if label.startswith("target/")
              else "recent" if (end-hi).days<=7 else "history")
        rank=(old.get("tried") or "",old.get("since") or "",not n,lo,hi,label)
        lanes[lane].append((rank,job))
    for group in lanes.values():
        group.sort(key=lambda pair:pair[0])
    while lanes:
        for lane in sorted(lanes,key=lambda name:(lanes[name][0][0],name)):
            yield lane,lanes[lane].pop(0)[1]
            if not lanes[lane]:
                del lanes[lane]


def listing_ranges(start, end, reserved):
    """Subtract daily listings that already have their own checkpoint."""
    from datetime import date
    from .tracker import subtract
    ranges=[[str(start),str(end),0]]
    for left,right,_ in reserved:
        ranges=[part for window in ranges for part in subtract(window,left,right)]
    return [(date.fromisoformat(lo),date.fromisoformat(hi)) for lo,hi,_ in ranges]


def resume(client, name, policy, queries, end):
    from .collector import collect
    from datetime import date, timezone
    import time
    terms={k:q for k,q,*_ in queries}
    prior=policy.get("history",{}).get(name,{})
    saved={(item["topic"],*item["window"]):item for item in prior.get("queue",[])}
    jobs=[]
    for (src,label),windows in policy.get("catchup",{}).items():
        if src!=name:
            continue
        for lo,hi,cursor in windows:
            query=saved.get((label,lo,hi,cursor),{}).get("query") or terms.get(label)
            if name=="arxiv" and label=="category/cs.CV":
                query=label
            if not query and label.startswith("target/"):
                query=policy["venue_queries"].get(label.split("/")[1])
            if name=="hf" or query:
                jobs.append((label,query,date.fromisoformat(lo),date.fromisoformat(hi),cursor,True))
    if policy["supplement"][name]=="fresh" or not jobs or policy.get("include_delta"):
        for label,q in ([("",None)] if name=="hf" else terms.items()):
            stop=policy.get("last_ok",{}).get((name,label))
            start=min(end,date.fromisoformat(stop)+timedelta(days=1)) if stop else end
            if name=="hf":
                # A broad delta must not retry a delayed day or restart a paged one.
                held=policy.get("catchup",{}).get((name,label),[])
                jobs.extend((label,q,lo,hi,0,False) for lo,hi in listing_ranges(start,end,held))
            else:
                jobs.append((label,q,start,end,0,False))
    now=datetime.now(timezone.utc)
    result=[]
    spent={}
    limits=policy.get("lanes",{}) if name=="crossref" else {}
    scheduled=list(fair_windows(jobs,prior.get("queue",[]),end,now))
    recent_only=limits.get("recent_only") if scheduled and all(k=="recent" for k,_ in scheduled) else None
    for lane,(label,q,lo,hi,cursor,retry) in scheduled:
        if len(result)>=policy["catchup_budget"] or client and name in client.blocked:
            break
        count,seconds=spent.get(lane,(0,0))
        # Use the dedicated recent-only allowance only when no other lane is due.
        # The client still enforces the original source request and clock limits.
        bound=recent_only or limits.get(lane)
        if bound and (count>=bound[0] or seconds>=bound[1]):
            continue
        tick=time.monotonic()
        single=bool(client and name=="crossref" and retry and lo==hi)
        if bound or single:
            base=client.policy
            ticket=saved.get((label,str(lo),str(hi),cursor),{})
            client.policy=dict(base,deposit_checkpoint=ticket.get("partitions"))
            # A short day can have a bad terminal cursor even below the volume threshold.
            if single and ticket.get("reason") in ("total_changed","short_page","repeated_page","missing_cursor"):
                client.policy["partition_retry"]=True
            if bound:
                client.policy.update(request_budget=min(base["request_budget"],len(client.calls)+bound[0]-count),
                                     time_budget=min(base["time_budget"],tick-client.started+bound[1]-seconds))
        try:
            rows,audit=collect(client,name,lo,hi,q,cursor,retry)
        finally:
            if bound or single:
                client.policy=base
        audit["lane"]=lane
        spent[lane]=(count+len(audit.get("calls",[])),seconds+time.monotonic()-tick)
        result.append((label or None,rows,audit))
        if client and (len(client.calls)>=policy["request_budget"] or
                       time.monotonic()-client.started>=policy["time_budget"]):
            break
    return result


def receipt(status="unknown", stamp=None, previous=None, sources=None, **extra):
    before = previous or {}
    success = stamp if status=="success" else before.get("last_success_at")
    uid = os.getenv("GITHUB_RUN_ID","")
    run = uid if uid.isdecimal() and stamp else None
    data = dict(scheduled_at=None,started_at=None,finished_at=stamp,last_success_at=success,
                last_success_day=local(success) or None,status=status,source_status=sources or {},
                new_candidates=None,new_indexed=None,updated_records=None,backfilled_records=None,
                pending_windows=None,error_category=None,workflow_run_id=run)
    data.update(extra)
    return data


def collection(sources, now, old=None, expected=(), started=None):
    states = {}
    for k,h in sources.items():
        ok = h["statuses"].get("ok",0)+h["statuses"].get("unchanged",0)
        states[k] = ("failed" if not ok else "partial" if h.get("gaps") or h.get("limited")
                     or sum(h["statuses"].values())>ok else "success")
    for k in expected:
        if k not in sources or local(sources[k].get("last_success"))!=local(now):
            states[k] = "failed" if k in sources else "unknown"
    success = any(s in ("success","partial") for s in states.values())
    status = ("failed" if not success else "success" if all(s=="success" for s in states.values()) else "partial")
    return receipt(status,now,old,states,started_at=started,
                   pending_windows=sum(h.get("gaps",0) for h in sources.values()),
                   error_category=None if status=="success" else "incomplete" if success else "source_failure")


def freshness(health, rows, pulse, specs, now):
    reference=datetime.fromisoformat(now)
    result={}
    for name,h in health.items():
        news=specs.get(name,{}).get("kind")=="news"
        days=14 if news else 8 if name in CORE else 180
        pool=[r for r in rows if name in r.get("sources",[])]
        latest=max((r.get("date") or "" for r in pool if len(r.get("date") or "")>=10),default="")
        newest=(h.get("latest_content") or latest)[:10]
        seen=[datetime.fromisoformat(r["first_seen_at"].replace("Z","+00:00")) for r in pool if r.get("first_seen_at")]
        age=(reference.date()-datetime.fromisoformat(newest).date()).days if newest else None
        state=h.get("state","unknown")
        if news and not specs[name].get("enabled",True):
            state="paused"
        elif h.get("errors",{}).get("throttled"):
            state="throttled"
        elif state in ("normal","unchanged","empty","unknown"):
            if h.get("gaps"):state="incomplete"
            elif age is not None and age>days:state="stale"
            elif h.get("zero_streak",0)>=3:state="check_query"
        result[name]=dict(state=state,content=newest or None,selected=latest or None,
                          day=sum(0<=(reference-d).total_seconds()<=86400 for d in seen),
                          week=sum(0<=(reference-d).total_seconds()<=604800 for d in seen),
                          parse_error_rate=round(h.get("parse_errors",0)/max(1,sum(h["statuses"].values())),4)
                          if "parse_errors" in h else None)
    for name,h in pulse.get("health",{}).items():
        if h.get("checked"):
            result[name]=dict(state=h["status"],checked=h["checked"],count=h.get("count"))
    return result


def tasks(health, old, rows, pulse, issues, specs):
    result = {k:old.get(k) or receipt() for k in TASKS}
    def advance(key, stamp, record):
        prev = result[key]
        if not stamp or stamp <= (prev.get("finished_at") or ""):
            return
        start = os.getenv("PF_START")
        if key!="deployment" and start and record["workflow_run_id"] and stamp >= start:
            record["started_at"] = start
            slot = os.getenv("PF_SLOT","")
            if slot in ("17 22 * * *","17 2,7,13 * * *","41 */2 * * *","41 1-23/2 * * *","11 * * * *","41 * * * *"):
                dt = datetime.fromisoformat(start)
                minute=int(slot.split()[0])
                hours={"17 22 * * *":[22],"17 2,7,13 * * *":[2,7,13]}.get(slot,range(24))
                record["scheduled_at"]=max(t for h in hours for d in [0,1] if
                    (t:=dt.replace(hour=h,minute=minute,second=0)-timedelta(days=d))<=dt).isoformat()
        elif key!="deployment":
            record["workflow_run_id"]=None
        result[key] = record
    for key,kind in (("papers","paper"),("news","news")):
        group = {k:h for k,h in health.items() if specs.get(k,{}).get("kind")==kind and specs[k].get("enabled",True) and
                 (kind=="news" or k in CORE) and h.get("ingestion_mode") not in ("recovery","backfill")}
        if not group:
            continue
        stamp = max(h["checked_at"] for h in group.values())
        task = collection(group,stamp,result[key],CORE if kind=="paper" else (),
                          max((h.get("started_at") or "" for h in group.values()),default="") or None)
        if not task["last_success_at"]:
            # Initial migration can establish a complete prior day only with all sources.
            dates = [h.get("last_success") for h in group.values()]
            if (all(dates) and len(set(map(local,dates)))==1 and local(max(dates))<local(stamp)
                    and (kind=="news" or set(group)==set(CORE))):
                task.update(last_success_at=max(dates),last_success_day=local(max(dates)))
        advance(key,stamp,task)
    if pulse.get("stamp"):
        states={k:h["status"] for k,h in pulse["health"].items()}
        passed=sum(x=="ok" for x in states.values())
        status="failed" if not passed else "partial" if passed<len(states) else "success"
        advance("trending",pulse["stamp"],receipt(status,pulse["stamp"],result["trending"],states))
    for key, stamps in (
        ("daily",[i["updated"] for i in issues]),
        ("reading",[r.get("ai",{}).get("at") for r in rows]),
        ("fulltext",[r.get(k,{}).get("checked") for r in rows for k in ("deep","study","qstudy","body_check")]),
        ("assessment",[r.get("quality",{}).get("reviewed_at") for r in rows if r.get("quality",{}).get("model")])):
        times = [datetime.fromisoformat(s.replace("Z","+00:00")) for s in stamps if s and len(s)>10]
        if times:
            from datetime import timezone
            stamp = max(times).astimezone(timezone.utc).isoformat()
            advance(key,stamp,receipt("success",stamp,result[key]))
    # Only an already verified run may supply the deployment timestamp.
    last=os.getenv("PF_VERIFIED","").split(",")
    if len(last)==2 and last[0].isdecimal():
        stamp=datetime.fromisoformat(last[1].replace("Z","+00:00")).isoformat()
        advance("deployment",stamp,receipt("success",stamp,workflow_run_id=last[0]))
    # Independent task states survive unrelated runs.
    return result
