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
    name = re.search(r"(?i)(?<![a-z0-9])(gemma|gpt|claude|qwen|gemini|llama|granite|dino|medgemma|deepseek|grok|mistral)[ -]?(\d+(?:\.\d+)*(?:[- ](?:pro|flash|mini|nano|turbo|ultra))?)(?![a-z0-9])",title)
    x.pop("signal",None)
    action = next((a for a,p in [
        ("correction",r"^(?:correction(?: |:|：|$)|erratum|更正|纠正)|\bcorrection to (?:the |our )?(?:release|announcement)"),
        ("withdrawal",r"withdrawn|retracted|撤回|撤稿"),
        ("weights",r"open weights|weights released|开放权重"),
        ("code",r"code release|code available|代码开源"),
        ("release",r"^(?:introducing|announcing)\b|\b(?:announces|releases?|launches|unveils)\s|发布|推出")] if re.search(p,title,re.I)),None)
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


# Only public, attributable metadata participates in linking.
ALIASES = {"英伟达":"nvidia","谷歌":"google","微软":"microsoft","亚马逊":"amazon","苹果":"apple",
           "字节跳动":"bytedance","通义千问":"qwen","阿里巴巴":"alibaba","收购":"acquires",
           "开源":"open source","正式发布":"releases","发布":"releases","推出":"releases"}
def signature(title):
    t=title.casefold()
    for cn,en in ALIASES.items():
        t=t.replace(cn," "+en+" ")
    words=re.findall(r"[a-z0-9]+(?:\.[0-9]+)*|[\u4e00-\u9fff]{2,}",t)
    return [w for w in words if w not in "a with the in of to from by at its this and for on ai new how is will".split()]


def canonical(value):
    from urllib.parse import parse_qsl, urlencode
    u=urlsplit(value)
    query=urlencode(sorted((k,v) for k,v in parse_qsl(u.query) if not re.match("utm_|fbclid|gclid",k,re.I)))
    return (u.hostname or "").lower().removeprefix("www.")+u.path.rstrip("/")+("?"+query if query else "")


def assign(reports,policy):
    groups,lookup,seen={}, {}, {}
    links=policy.get("bindings",{})
    for r in sorted(reports,key=lambda x:(x.get("first_seen_at") or x["published_at"],x["id"])):
        key,org=identify(r)
        source=(r.get("sources") or [""])[0]
        info=policy.get("sources",{}).get(source,{})
        media=info.get("editorial")=="media"
        org=r.get("origin") or info.get("org") or {"google":"Google","deepmind":"Google","mit":"MIT","hf_blog":"Hugging Face"}.get(source) or org
        sig=signature(r.get("title",""))
        exact=" ".join(sig)
        url=canonical(r["url"])
        action=r.get("action")
        rule=links.get(r["id"],{})
        reason,confidence="individual",1.0
        if rule or r.get("event_key"):
            key=rule.get("key",key)
            reason="review"
        elif r.get("signal"):
            reason="version + action"
        elif url in lookup:
            key=lookup[url]
            reason="canonical URL"
        else:
            key=r["url"].rstrip("/")
            if len(sig)>=5:
                for other,otherkey,terms in reversed(seen.get(action,[])):
                    if abs((instant(r["published_at"])-instant(other["published_at"])).total_seconds())>72*3600:
                        continue
                    if set(re.findall(r"\d+(?:\.\d+)*",exact))!=set(re.findall(r"\d+(?:\.\d+)*"," ".join(terms))):
                        continue
                    match=len(set(terms)&set(sig))/len(set(terms)|set(sig))
                    if sig==terms or (action and len(set(sig))>=7 and match>=.84 and sig[:2]==terms[:2]):
                        key,reason,confidence=otherkey,"headline overlap",round(match,3)
                        break
            seen.setdefault(action,[]).append((r,key,sig))
        lookup[url]=key
        entries=groups.setdefault(key,[])
        if r.get("signal") and not rule and entries and abs((instant(r["published_at"])-instant(entries[0]["published_at"])).days)>7:
            key+=":"+r["published_at"][:10]
            entries=groups.setdefault(key,[])
        repeat=next((p for p in entries if canonical(p["url"])==url or
                     (len(sig)>=5 and sig==signature(p.get("title","")))),None)
        r["attribution"]=dict(org=org,role="media" if media else "official",by=reason,confidence=confidence,
                               reference=rule.get("reference"),copy=repeat["id"] if repeat else rule.get("copy"),step=rule.get("step"))
        # An outbound citation is neither an event merge nor a new catalog entry.
        cited=policy.get("outbound",{}).get(r["id"])
        if cited:
            r["attribution"]["cited"]=list(dict.fromkeys(cited))
        entries.append(r)
    return groups


def measure(entries,stamp,hours,window,advances,reactions,weights):
    def age(x):
        return (instant(stamp)-instant(x["published_at"])).total_seconds()/3600
    active=[r for r in entries if 0<=age(r)<=window and not r["attribution"]["copy"]]
    chains={r["attribution"]["org"] for r in active}
    recent=len({r["attribution"]["org"] for r in active if age(r)<=min(window,24)}-
               {r["attribution"]["org"] for r in entries if age(r)>24})
    coverage=len(chains)
    factors=dict(coverage=min(coverage/3,1),velocity=min(recent/3,1),
                 growth=min(len({r["attribution"]["org"] for r in active if age(r)<=6})/3,1),
                 community=min(1,max(0,reactions)),freshness=2**(-2*max(hours,0)/window),
                 progress=min(1,len([r for r in advances if 0<=age(r)<=window])/2))
    parts={k:round(factors[k]*weight,2) for k,weight in weights.items()}
    score=round(min(40 if coverage<=1 else 100,sum(parts.values())),2)
    return (score if 0<=hours<=window and coverage else None),parts,recent


def sample(entries,stamp,heat,chains,advances,discussions):
    # Retain real observations, coalescing dense retries and thinning older history.
    head=entries[0]
    points={}
    for p in head.get("samples",[]):
        age=(instant(stamp)-instant(p[0])).total_seconds()
        if 0<=age<=720*3600:
            bucket=300 if age<86400 else 3600 if age<259200 else 21600
            points[bucket,int(instant(p[0]).timestamp())//bucket]=p
    if heat.get("720") is not None:
        points[300,int(instant(stamp).timestamp())//300]=[stamp,heat["720"],chains,len(entries),len(advances),len(discussions)]
    head["samples"]=sorted(points.values())[-448:]


def group(reports, stamp, policy=None, community=()):
    policy = policy or {"windows":[24,72,168,720]}
    buckets = assign(reports,policy)
    notices = {}
    for x in reports:
        x.pop("event_notice",None)
        key,origin = identify(x)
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
        origins = {x["attribution"]["org"] for x in entries if not x["attribution"]["copy"]}
        for x in entries:
            x["attribution"]["role"]="repeat" if x["attribution"]["copy"] else x["attribution"]["role"]
        advances = [x for x in entries if x["attribution"]["step"] or (x.get("progress") and x.get("verified"))]
        refs={canonical(x["attribution"]["reference"]) for x in entries if x["attribution"]["reference"]}
        joined = [x for x in community if x.get("news") in {r["id"] for r in entries} or canonical(x["url"]) in refs]
        discussions = sorted({x["discussion"] for ev in joined for x in ev["items"] if x.get("discussion")})
        reaction = max([(x["parts"].get("growth") or 0)/20 for x in joined if x["current"]]+[0])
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
        record.update(evidence_chains=len(refs) if refs else len(origins),latest_report=entries[-1]["published_at"], advances=[x["id"] for x in advances],
                      discussions=discussions, publishers=len({u["sources"][0] if u.get("sources") else identify(u)[1] for u in entries}))
        heat,parts = {},{}
        for w in policy.get("periods",policy["windows"]):
            if policy.get("balance"):
                score,points,added=measure(entries,stamp,hours,w,advances,reaction,policy["balance"])
                heat[str(w)]=None if disputed else score
                parts[str(w)]=dict(points=points,chains=len(origins),hours=round(hours,2),rule=policy["revision"],added=added)
                continue
            independent = {identify(x)[1] for x in entries if
                           0 <= (instant(stamp)-instant(x["published_at"])).total_seconds() <= w*3600}
            parts[str(w)] = dict(chains=len(independent),hours=round(hours,2),rule=policy.get("revision","8.9-1"))
            heat[str(w)] = None if disputed else attention(hours, w, len(independent),
                                                         last.get("progress",0) if advances else 0,
                                                         weights=policy.get("weights"))
        sample(entries,stamp,heat,len(origins),advances,discussions)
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
