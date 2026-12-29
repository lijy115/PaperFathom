"""One factual bulletin per Beijing day. Stable RSS GUIDs and immutable revisions."""
import hashlib
import json
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from xml.etree import ElementTree as ET

BASE = "https://lijy115.github.io/PaperFathom/"
CN = timezone(timedelta(hours=8))


def local(stamp):
    if not stamp or len(stamp) <= 10:
        return stamp or ""
    return datetime.fromisoformat(stamp.replace("Z","+00:00")).astimezone(CN).date().isoformat()


def excerpt(row):
    """Return one sourced sentence. A title-only translation cannot establish results."""
    if row.get("alerts") or row.get("status")=="notice" or row.get("kind")!="paper":
        return ""
    a=row.get("ai") or {}
    if a.get("basis")=="abstract":
        sentence=a.get("one_line","")
    elif a.get("title_zh"):
        sentence="题名关注"+a["title_zh"].rstrip("。")+"。"
    else:
        return ""
    return sentence if 5<=len(sentence)<=155 else ""


def overview(day, rows, cache):
    # Only approved text can be selected. The model never authors a new result.
    lookup={x["id"]:excerpt(x) for x in rows if excerpt(x) and not x.get('alerts')}
    plans=sorted((v for v in cache.values() if v.get("kind")=="digest" and v.get("day")==day and v.get("order")),
                 key=lambda v:v["at"],reverse=True)
    order=[]
    for plan in plans:
        order=[r["id"] for r in plan["order"] if r["id"] in lookup and
               hashlib.sha256(lookup[r["id"]].encode()).hexdigest()==r["hash"]]
        if order:
            break
    ranked=sorted(rows,key=lambda r:(r.get("date",""),r.get("level",0),r["id"]),reverse=True)
    result=[]
    length=0
    for uid in dict.fromkeys(order+[r["id"] for r in ranked if r["id"] in lookup]):
        sentence=lookup[uid]
        if length+len(sentence)>345 or any(item["text"]==sentence for item in result):
            continue
        result.append(dict(id=uid,text=sentence))
        length+=len(sentence)
        if length>=225 or len(result)>=6:
            break
    return dict(method="selection" if order else "extract" if result else "facts",items=result)


def revisit(rows,day,excluded):
    from .quality import formal
    picks=[r for r in rows if r["id"] not in excluded and r["kind"]=="paper" and formal(r)
           and r.get("level",0)>=3 and r["added"]<day and r.get("date") and r["date"]<=day
           and not r.get("alerts") and r.get("status")!="notice" and r.get("reason")]
    cutoff=(datetime.fromisoformat(day)-timedelta(days=7)).date().isoformat()
    picks.sort(key=lambda r:(r["date"]>=cutoff,r["level"],r.get("quality",{}).get("P",0),r["date"],r["id"]),reverse=True)
    return picks[:5]


COLUMNS = {
    "lead":"今日头条", "hot":"热点新闻", "live":"实时快讯精选", "front":"前沿科研",
    "selected":"学术论文精选", "open":"开源模型与资源", "watch":"值得继续关注",
}


def compose(day, rows, stats, pulse, projects, work, sources):
    """Freeze public evidence by editorial identity, independent of the build clock."""
    import re
    lookup={x["id"]:x for x in rows}
    def origin(r):
        return " / ".join(sources.get(k,{}).get("label",k) for k in r.get("sources",[]))
    def headline(r):
        return r.get("title_zh") or r["title"]
    news=[x for x in rows if x["kind"]=="news" and local(x.get("published_at"))==day]
    news.sort(key=lambda r:(r["published_at"],r["id"]),reverse=True)
    groups={}
    for r in news:
        groups.setdefault(r["event"],[]).append(r)
    roots=[lookup[(group[0].get("reports") or [group[0]["id"]])[0]] for group in groups.values()]
    health={k:(work[k]["status"] if local(work[k].get("finished_at"))==day else "waiting")
            for k in ("papers","news","trending") if k in work}
    columns={k:[] for k in COLUMNS}
    seen=set()
    def add(section,uid,title,source,date,note="",reason="",**extra):
        if uid in seen:
            return
        seen.add(uid)
        columns[section].append(dict(id=uid,title=title,source=source,date=date,
                                     note=note or "",reason=reason or "",**extra))
    candidates=sorted(roots,key=lambda x:(x.get("chains",1),bool(x.get("advances")),
                      (x.get("heat",{}).get("24") or 0),x["id"]),reverse=True)
    from .news import market_only
    market_count=0
    for r in candidates:
        if market_only(r) and market_count>=2:
            continue
        x=next((item for item in groups[r["event"]] if item.get("eligible",True)),None)
        if not x:
            continue
        if re.search("优惠|限时|补贴|预约|预热|轻薄|手机|获刑|招聘|突发！|震惊|financial management|customer story",x["title"],re.I):
            continue
        if not columns["lead"]:
            section="lead"
        elif len(columns["hot"])<5:
            section="hot"
        elif r.get("advances") and len(columns["watch"])<2:
            section="watch"
        else:
            continue
        market_count+=int(market_only(r))
        articles=groups[r["event"]]
        by=" / ".join(dict.fromkeys(origin(y) for y in articles))
        why="多篇报道可对照时间线" if len(articles)>1 else "单一当日报道，细节以原始来源为准"
        add(section,x["id"],headline(x),by,x["published_at"],x.get("brief"),why,
            event=r["event"],heat=round(r.get("heat",{}).get("24") or 0,1) if r.get("heat",{}).get("24") is not None else None,
            basis="announcement" if x.get("source_type")=="official" or x.get("attribution",{}).get("role")=="official" else "report")
    for field,section,limit in (("picks","selected",8),("frontier","front",4)):
        pool=[lookup[k] for k in stats.get(field,[]) if k in lookup and k not in stats.get("backfill",[])]
        for r in sorted(pool,key=lambda r:(r.get("level",0),r.get("date",""),r["id"]),reverse=True):
            if len(columns[section])>=limit:
                break
            if (r.get("level",0)<2 or r.get("alerts") or r.get("status")=="notice"
                or r.get("ai",{}).get("basis")!="abstract" or not excerpt(r)):
                continue
            add(section,r["id"],headline(r),r.get("venue_code") or origin(r),r.get("date",""),
                excerpt(r),r.get("reason") if section=="selected" else "近七日公开 · 摘要导读",
                original=r["title"],status=r.get("status"),basis="abstract",code=bool(r.get("repository")),
                full=bool(r.get("quality",{}).get("readable")))
    signals=sorted(pulse.get("events",[]),key=lambda r:(r.get("score",0),r["id"]),reverse=True)
    hubs={x["rid"]:x for x in signals if x.get("rid")}
    repos={x["id"]:x for x in projects.values()}
    for uid in sorted(stats.get("resources",[]),key=lambda k:(k not in hubs,k)):
        if len(columns["open"])>=5:
            break
        if uid in hubs:
            x=hubs[uid]
            obs=x["items"][0]
            add("open",uid,x["title"]," / ".join(x["platforms"]),x["first"],
                obs.get("description") or obs.get("task"),license=obs.get("license"),basis="resource")
        elif uid in repos:
            res=repos[uid]
            item=res["papers"][0]
            add("open",uid,res["name"],origin(item),day,headline(item),
                license=(res["card"] or item.get("repo_info") or {}).get("license"),basis="resource")
    for x in signals:
        if len(columns["live"])>=4:
            break
        if local(x.get("first"))!=day or x.get("news") or x.get("event") in groups or x.get("rid") in seen or x.get("rid") in stats.get("resources",[]):
            continue
        add("live",x["id"],x["title"]," / ".join(x["platforms"]),x["first"],
            x["items"][0].get("description"),basis="community")
    return dict(day=day,columns={k:v for k,v in columns.items() if v},health=health,
                reports=[r["id"] for r in news],events=[r["id"] for r in roots],
                outlets=sorted({origin(x) for x in news if origin(x)}))


def destination(x):
    uid=x["id"]
    if x.get("event"):
        return "events/"+x["event"]
    return {"paper":"papers","r":"code","event":"trending"}[uid.split("-")[0]]+"/"+uid


def editorial(bundle,cache):
    from .ai import digest_job, validate_digest
    job=digest_job(bundle)
    hit=cache.get(job["key"]) if job else None
    if hit and hit.get("kind")=="combined" and hit.get("paragraphs"):
        try:
            parts=validate_digest(hit,job)
            return dict(bundle,summary=[dict(id=job["labels"][x["source"]],text=x["text"]) for x in parts],edited=hit["at"])
        except (KeyError,TypeError,ValueError):
            pass
    return bundle


def issue(db, rows, stamp, stats=None, cache=None, projects=None, digest=None):
    day = local(stamp)
    previous = [json.loads(x[0]) for x in db.execute(
        "SELECT payload FROM issues WHERE day=? ORDER BY revision", (day,))]
    first = previous[0] if previous else {}
    from .quality import formal
    candidates = [x for x in rows if day in (x["added"], x.get("changed"),local(x.get("first_indexed_at")),local(x.get("first_fulltext_at"))) and (
        x["kind"]=="news" or formal(x) or x.get("status")=="notice")]
    if stats and stats["status"] not in ("success","partial"):
        return
    # A partial issue may report real events, never a confirmed zero or a retrospective alone.
    if stats and stats["status"]=="partial" and not stats["indexed"] and not candidates:
        return
    zero=bool(stats and stats["status"]=="success" and not stats["indexed"])
    if not candidates and not zero and not (stats and stats["indexed"]):
        return
    from .health import historical
    groups = {}
    seen = set()
    for x in sorted(candidates, key=lambda p: (p.get('level',0),p.get("focus",False),p.get("quality",{}).get("P",p.get("assessment",{}).get("range",[0])[0]),p["date"],p["id"]), reverse=True):
        if x.get("event"):
            if x["event"] in seen or x["id"]!=x["reports"][0] and not x.get("progress"):
                continue
            seen.add(x["event"])
        if x.get("event_notice") or x.get("status") == "notice" or x.get("action") in ("withdrawal","correction"):
            section = "notice"
        elif x["added"] != day and local(x.get("first_indexed_at"))!=day:
            section = "changes"
        elif x["kind"] == "news":
            section = "news" if x["date"] and x["date"] >= (datetime.fromisoformat(day)-timedelta(days=7)).date().isoformat() else "archive"
        elif historical(x["date"],(datetime.fromisoformat(day)-timedelta(days=7)).date().isoformat()):
            section = "archive"
        elif stats and x.get("ai",{}).get("basis")!="abstract" and not x.get("deep"):
            section="tracking"
        elif x.get("quality") and x["level"]==4 and (not stats or x["id"] in stats["picks"]):
            section = "featured"
        elif x.get("quality") and x["status"]=="preprint" and x["level"]>=3:
            section = "preprints"
        elif stats and set(x["domains"]) & {"B02","B03"}:
            section="B02" if "B02" in x["domains"] else "B03"
        elif x.get("venue_code") and x.get("status")=="published":
            section = "venues"
        else:
            section = next((k for k in ["B02","B03","A03","A04","A06","A05","A07","A08","A09","A10","A02","A01"]
                            if k in x["domains"]+x["directions"]), "other")
        if len(groups.setdefault(section, [])) < (10 if section=="featured" else 6):
            groups[section].append(x["id"])
        if x.get("repository") and section!="archive":
            refs = groups.setdefault("code", [])
            if len(refs) < 6:
                refs.append(x["id"])
    retrospective={}
    if zero:
        for x in revisit(rows,day,{r["id"] for r in candidates}):
            groups.setdefault("revisit",[]).append(x["id"])
            candidates.append(x)
            retrospective[x["id"]]=dict(date=x["date"],admitted=local(x.get("first_indexed_at")),
                                           discovered=x["added"],reason=x["reason"])
    if not groups and not zero:
        return
    by_id = {x["id"]:x for x in candidates}
    facts = [[k, by_id[k]["title"], by_id[k].get("version"), by_id[k].get("repository"),
              by_id[k].get("status"),by_id[k].get("title_zh"),by_id[k].get("changed")] for keys in groups.values() for k in keys]
    # Freeze the exact sentences, source IDs and scope printed in this revision.
    briefs = {}
    highlights = []
    for section, keys in groups.items():
        if section in ("notice","code","archive","revisit"):
            continue
        for key in keys:
            row = by_id[key]
            a = row.get("ai")
            if not a or section=="tracking" or row.get("alerts") or row.get("status")=="notice":
                continue
            briefs[key] = dict(text=a["one_line"],basis=a["basis"],model=a["model"],at=a["at"])
            if row.get("level",0)>=(4 if row.get("quality") else 3) and a.get("reason") and a.get("question") and a.get("method"):
                highlights.append(dict(id=key,reason=a["reason"],idea=(row.get("transfer") or {}).get("question"),question=a["question"],
                                       method=a["method"],gap=a.get("gap"),section=section))
    # One lead per field first. Short text is extractive, so no new model claims enter the daily.
    highlights.sort(key=lambda h:(by_id[h["id"]]["level"],by_id[h["id"]]["date"]),reverse=True)
    chosen = {}
    for highlight in highlights:
        chosen.setdefault(highlight["section"],highlight)
    highlights=(list(chosen.values())+[h for h in highlights if h not in chosen.values()])[:3]
    material = [groups, facts] + (["RQ-1"] if any(x.get("quality") for x in candidates) else [])+([briefs,highlights] if briefs else [])
    if stats:
        overview_ids=set(stats["indexed"])-set(stats["backfill"])
        recent=[r for r in candidates if r["id"] in overview_ids]
        lead=overview(day,[r for r in recent if r.get("ai",{}).get("basis")=="abstract"],cache or {})
        material.extend([lead,retrospective,projects or [],{k:v for k,v in stats.items() if k not in ("observations","raw","retained","matches","duplicates","complete_audit")}])
    if digest:
        material.append(digest)
    fingerprint = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
    if previous and previous[-1]["hash"] == fingerprint:
        return
    number = first.get("number") or 1+db.execute("SELECT count(distinct day) FROM issues").fetchone()[0]
    record = dict(day=day, policy="RQ-1", number=number, revision=len(previous)+1, published=first.get("published",stamp),
                  updated=stamp, groups=groups, hash=fingerprint,
                  headlines={k:by_id[k].get("title_zh") or by_id[k]["title"] for k in dict.fromkeys(
                      k for keys in groups.values() for k in keys)})
    if stats:
        record["stats"]={k:v for k,v in stats.items() if k not in ("observations","matches")}
        record.update(overview=lead,zero=zero,retrospective=retrospective,projects=projects or [])
    if briefs:
        record.update(briefs=briefs,highlights=highlights)
        reviewed=[by_id[uid]["quality"]["reviewed_at"] for uid in briefs if by_id[uid].get("quality",{}).get("model")]
        record["updated"]=max([stamp,*reviewed,*(i["updated"] for i in previous),*(datetime.fromisoformat(v["at"]).astimezone(timezone.utc).isoformat()
                                         for v in briefs.values())],key=lambda s:datetime.fromisoformat(s.replace("Z","+00:00")))
    if digest:
        record["digest"]=digest
        record["stats"].update(reports=digest["reports"],events=digest["events"],news_status=digest["health"].get("news"))
        record["updated"]=max([record["updated"],digest.get("edited",stamp)],key=lambda s:datetime.fromisoformat(s.replace("Z","+00:00")))
    db.execute("INSERT INTO issues VALUES(?,?,?)",(day,record["revision"],json.dumps(record)))


# Published identifiers remain stable even if the public site changes domain.
GUID_ROOT = "https://lijy115.github.io/PaperFathom/"
LEGACY_DAYS = frozenset({"2026-12-26", "2026-12-27"})


def ordered_groups(issue):
    """Archived JSON sorts keys. Keep editorial order independent of serialization."""
    order="notice featured preprints news changes A01 A02 A03 B02 B03 A04 A05 A06 A07 A08 A09 A10 venues other code tracking archive revisit".split()
    groups=issue["groups"]
    return {k:groups[k] for k in order+sorted(set(groups)-set(order)) if k in groups}


def feed(issues, by_id, base=BASE):
    root = ET.Element("rss",version="2.0")
    channel = ET.SubElement(root,"channel")
    ET.SubElement(channel,"title").text = "PaperFathom 今日日报"
    ET.SubElement(channel,"link").text = base+"daily/"
    ET.SubElement(channel,"description").text = "PaperFathom Daily Digest · 科技新闻、实时快讯、学术论文与开源资源"
    def summary(item,key):
        row=by_id[key]
        title=item.get("headlines",{}).get(key,row["title"])
        if row.get("status")=="notice" or row.get("event_notice") or row.get("action") in ("withdrawal","correction"):
            return "[更正或撤回提示] "+title
        return title+(" — AI · "+item["briefs"][key]["text"] if key in item.get("briefs",{}) else "")
    for item in issues[:30]:
        entry = ET.SubElement(channel,"item")
        ET.SubElement(entry,"title").text = f'第 {item["number"]} 期 · {item["day"]} · 修订 {item["revision"]}'
        link = base+"daily/"+item["day"]+"/"
        ET.SubElement(entry,"link").text = link
        day = item["day"]
        guid = GUID_ROOT+("#/daily/"+day if day in LEGACY_DAYS else "daily/"+day+"/")
        ET.SubElement(entry,"guid").text = guid
        ET.SubElement(entry,"pubDate").text = format_datetime(datetime.fromisoformat(item["published"]))
        prefix = "今日检索完成，暂无符合收录标准的新论文。 " if item.get("zero") else ""
        if item.get("digest"):
            digest=item["digest"]
            lines=[x["text"] for x in digest.get("summary",[])] or [
                digest["columns"][k][0]["title"] for k in COLUMNS if digest["columns"].get(k)]
            ET.SubElement(entry,"description").text=prefix+" ｜ ".join(lines)
            continue
        ET.SubElement(entry,"description").text = prefix+" ｜ ".join(summary(item,key) for key in dict.fromkeys(
            key for keys in ordered_groups(item).values() for key in keys if key in by_id))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)
