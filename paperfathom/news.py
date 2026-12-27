"""A report can join an event only through a supplied canonical evidence chain."""
from datetime import datetime
import re
from urllib.parse import urlsplit
from .catalog import digest


def instant(stamp):
    from datetime import timezone
    date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return date if date.tzinfo else date.replace(tzinfo=timezone.utc)


def attention(age, window, chains, progress=0, evidence=1, weights=None):
    if age < 0 or age > window or not chains or not evidence:
        return None
    weights = weights or dict(recency=40, independent=30, progress=20,evidence=10)
    return round(weights["recency"]*2**(-2*age/window)+weights["independent"]*min(1,chains/3)
                 +weights["progress"]*progress+weights["evidence"]*evidence, 2)


def identify(x):
    """Require a named release and explicit version + action before cross-linking publishers."""
    title = x.get("title","")
    name = re.search(r"(?i)\b(gemma|gpt|claude|qwen|gemini|llama|granite|dino|medgemma)[ -]?(\d+(?:\.\d+)*(?:[- ](?:pro|flash|mini|nano|turbo|ultra))?)\b",title)
    x.pop("signal",None)
    action = next((a for a,p in [
        ("correction",r"^(?:correction(?: |:|：|$)|erratum|更正|纠正)|\bcorrection to (?:the |our )?(?:release|announcement)"),
        ("withdrawal",r"withdrawn|retracted|撤回|撤稿"),
        ("weights",r"open weights|weights released|开放权重"),
        ("code",r"code release|code available|代码开源"),
        ("release",r"^(?:introducing|announcing)\b|\b(?:announces|releases)\s|正式发布|推出")] if re.search(p,title,re.I)),None)
    x["action"] = action
    if name and action:
        x["signal"] = name[1].lower()+"-"+name[2].lower().replace(" ","-")
    origin = x.get("origin") or urlsplit(x["url"]).hostname
    if x.get("event_key"):
        key = x["event_key"]
    elif x.get("signal"):
        key = x["signal"]+"-"+action
    else:
        key = x["url"].rstrip("/")
    return key,origin


def group(reports, stamp, policy=None):
    policy = policy or {"windows":[24,72,168,720]}
    buckets = {}
    notices = {}
    for x in reports:
        x.pop("event_notice",None)
        key,origin = identify(x)
        buckets.setdefault(key, []).append(x)
        if x.get("signal") and x.get("action") in ("withdrawal","correction"):
            notices.setdefault((origin,x["signal"]),[]).append(x)
    # Flag the linked release, never collapse different actions, dates or publishers.
    for x in reports:
        if x.get("action")=="release" and x.get("signal"):
            candidates=[n for n in notices.get((identify(x)[1],x["signal"]),[])
                        if instant(n["published_at"])>=instant(x["published_at"])]
            if candidates:
                x["event_notice"]=max(candidates,key=lambda n:instant(n["published_at"]))["id"]
    for key, entries in buckets.items():
        entries.sort(key=lambda x:(x["published_at"],x["id"]))
        origins = {identify(x)[1] for x in entries}
        advances = [x for x in entries if x.get("progress") and x.get("verified")]
        last = (advances or entries[:1])[-1]
        hours = (instant(stamp)-instant(last["published_at"])).total_seconds()/3600
        disputed = any(x.get("action") in ("withdrawal","correction") or x.get("disputed") or x.get("withdrawn") for x in entries)
        warning=next((x["event_notice"] for x in entries if x.get("event_notice")),None)
        if warning:
            disputed=True
            for x in entries:
                x["event_notice"]=warning
        record = dict(event="event-"+digest(key), reports=[x["id"] for x in entries],
                      chains=len(origins), event_at=last["published_at"], progress=bool(advances))
        heat,parts = {},{}
        for w in policy["windows"]:
            independent = {identify(x)[1] for x in entries if
                           0 <= (instant(stamp)-instant(x["published_at"])).total_seconds() <= w*3600}
            parts[str(w)] = dict(chains=len(independent),hours=round(hours,2),rule=policy.get("revision","8.9-1"))
            heat[str(w)] = None if disputed else attention(hours, w, len(independent),
                                                         last.get("progress",0) if advances else 0,
                                                         weights=policy.get("weights"))
        for x in entries:
            x.update(record, heat=heat,heat_parts=parts)
            history = x.get("heat_history",{})
            if any(value is not None for value in heat.values()):
                history[stamp[:10]] = heat
            x["heat_history"] = {k:history[k] for k in sorted(history)[-31:]}
    return reports


def related(rows):
    """Exact public identifiers link records. A model mention alone stays a candidate."""
    papers = [p for p in rows if p["kind"]=="paper" and p.get("status")!="notice"]
    for r in rows:
        r.pop("links",None)
    def add(x,y,why):
        x.setdefault("links",[]).append({"id":y["id"],"by":why})
    for n in (r for r in rows if r["kind"]=="news"):
        title = n["title"].casefold()
        ids = {i.casefold().rstrip(".,") for i in re.findall(
            r"(?i)(?:10\.\d{4,9}/[^ \t\n]+|\d{4}\.\d{4,5}(?:v\d+)?)",title)}
        ids |= {re.sub(r"v\d+$","",x) for x in ids}
        for p in papers:
            match = next((f for f in ("arxiv_id","doi") if p.get(f) and p[f].casefold() in ids),None)
            if match:
                add(n,p,match)
                add(p,n,match)
            elif p.get("repository") and p["repository"].rstrip("/")==n["url"].rstrip("/"):
                add(n,p,"repository")
                add(p,n,"repository")
            elif any(len(name)>=5 and re.search(r"(?<!\w)"+re.escape(name.casefold())+r"(?!\w)",title)
                     and re.search(r"(?<!\w)"+re.escape(name.casefold())+r"(?!\w)",p["title"].casefold())
                     for name in p.get("models",[])):
                if sum(i["by"]=="mention" for i in n.get("links",[]))<4:
                    add(n,p,"mention")
                    add(p,n,"mention")
