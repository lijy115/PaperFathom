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


def issue(db, rows, stamp, stats=None, cache=None, projects=None):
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
    ET.SubElement(channel,"title").text = "PaperFathom 科研日报"
    ET.SubElement(channel,"link").text = base+"daily/"
    ET.SubElement(channel,"description").text = "PaperFathom Research Daily · 论文、科研动态与代码线索"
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
        ET.SubElement(entry,"description").text = prefix+" ｜ ".join(summary(item,key) for key in dict.fromkeys(
            key for keys in ordered_groups(item).values() for key in keys if key in by_id))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)
