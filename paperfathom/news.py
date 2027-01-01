"""Bounded report retrieval, event adjudication, scored observations and verified resources."""
from collections import Counter, defaultdict
from datetime import datetime
import unicodedata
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
    name = VERSION.search(normalize(title))
    x.pop("signal",None)
    action = next((a for a,p in [
        ("correction",r"^(?:correction(?: |:|：|$)|erratum|更正|纠正)|\bcorrection to (?:the |our )?(?:release|announcement)"),
        ("withdrawal",r"withdrawn|retracted|撤回|撤稿"),
        ("preview",r"\b(?:plans? to|will|set to) (?:launch|release|unveil)\b|拟发布|将发布|预告|开启预约"),
        ("weights",r"open weights|weights released|releases? (?:the )?weights|开放权重|权重开源"),
        ("code",r"code release|code available|releases? (?:the )?code|代码开源|开源代码"),
        ("paper",r"technical report released|published (?:the )?paper|技术报告发布|发布技术报告"),
        ("release",r"^(?:introducing|announcing)\b|\b(?:announces|releases?|launches|unveils|ships|debuts)\s|发布|推出")] if re.search(p,title,re.I)),None)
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


# Bilingual topic tokens are recall hints. A shared topic cannot authorize a merge.
ALIASES = {
    "英伟达":"nvidia", "谷歌":"google", "微软":"microsoft", "亚马逊":"amazon", "苹果":"apple",
    "字节跳动":"bytedance", "通义千问":"qwen", "阿里巴巴":"alibaba", "魅族":"meizu", "腾讯":"tencent",
    "收购":"acquire", "开源":"opensource", "开放权重":"weights", "推出":"release", "发布":"release",
    "定档":"scheduled", "预告":"preview", "预览":"preview", "预售":"presale", "工程师":"engineer",
    "手机":"phone", "版本":"version", "移动版":"mobile", "桌面版":"desktop", "数据":"data",
    "新功能":"feature", "检测":"check", "测试":"test", "设备":"device", "关闭":"disable",
    "移除":"remove", "杀人":"kill", "允许":"allow", "某些情况":"circumstances", "特定情况":"circumstances",
    "投资者":"investor", "估值":"valuation", "营收":"revenue", "万亿":"trillion", "中国":"china",
    "联邦":"federal", "芯片":"chip", "出口":"export", "法案":"bill", "特朗普":"trump",
    "人工智能":"ai", "机器人":"robot", "自动驾驶":"autonomous driving", "英特尔":"intel",
    "数据中心":"datacenter", "太空":"space", "推理":"inference", "训练":"training",
}
NORMAL = {}
for _words in (
    "release releases released introduces introducing announce announces announcing launches unveils ships debuts",
    "disable disables disabled drops dropped removes remove removed", "check inspection detection", "allow allowed",
    "oversight regulator regulation regulates regulate", "propose proposes urges", "revenue revenues",
    "trillion 1t", "security cybersecurity cyber", "month monthly", "agent agents", "robot robots",
    "design designs designed designing", "physics physicists", "inside internal",
    "report reports",
    "chip chips", "model models", "tool tools", "restriction restrictions ban bans", "preview previews",
    "payment pay", "study studies", "platform platforms",
):
    NORMAL.update(dict.fromkeys(_words.split(), _words.split()[0]))
STOP = set(("a an it with the in of to from by at its this that and as for on ai new how is are can now up was "
            "we our their us has out what why or your more about all into his her s says say may latest first "
            "they over could help using use model technology company big best will after just under before").split())
ALIAS_RE = re.compile("|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True))))
VERSION = re.compile(r"(?i)(?<![a-z0-9])(gemma|gpt|claude(?: (?:opus|sonnet|haiku))?|qwen|gemini|llama|granite|dino|medgemma|deepseek|grok|mistral|glm|nano banana)[ -]?(\d+(?:\.\d+)*(?:[- ](?:pro|flash|mini|nano|turbo|ultra))?)(?![a-z0-9])")
NOTICES = {"correction", "withdrawal"}
STEPS = {"weights","code","paper","resumption","revision"}


def normalize(title):
    return re.sub("[‐‑–—]", "-", unicodedata.normalize("NFKC",title.casefold()))


def signature(title):
    t = ALIAS_RE.sub(lambda m:" "+ALIASES[m[0]]+" ", normalize(title))
    t = re.sub(r"\b1\s+trillion\b", "trillion", t)
    words = re.findall(r"[a-z0-9]+(?:\.[0-9]+)*|[\u4e00-\u9fff]{2,}", t)
    return [NORMAL.get(w,w) for w in words if w not in STOP]


def canonical(value):
    from urllib.parse import parse_qsl, urlencode
    u=urlsplit(value)
    query=urlencode(sorted((k,v) for k,v in parse_qsl(u.query) if not re.match("utm_|fbclid|gclid",k,re.I)))
    return (u.hostname or "").lower().removeprefix("www.")+u.path.rstrip("/")+("?"+query if query else "")


def references(report, policy):
    """Only explicit public references, never a match inferred from a company alone."""
    uid = report["id"]
    rule = policy.get("bindings",{}).get(uid,{})
    cited = list(dict.fromkeys(policy.get("outbound",{}).get(uid,report.get("attribution",{}).get("cited",[]))))
    cited=list(dict.fromkeys(cited+report.get("references",[])))[:12]
    return rule, cited, rule.get("reference")


def _series(row):
    """A repeated template identifies a series, not an individual release."""
    url=urlsplit(row["url"])
    name=(row.get("sources") or [row.get("source","")])[0]
    text=normalize(row.get("title",""))
    if name=="nbswire" and url.hostname=="www.stats.gov.cn":
        doc=re.fullmatch(r"/sj/zxfb/\d{6}/t(\d{8}_\d+)\.html",url.path)
        if doc:
            return ("statistical release",doc[1])
    if (name in ("hkbulletins","hkfinance","hktreasury") and url.hostname=="www.info.gov.hk"
            and re.search(r"投[標标](?:的)?[結结]果|tender results?",text)):
        doc=re.fullmatch(r"/gia/general/\d{6}/\d{2}/(P\d+)\.htm",url.path)
        if doc:
            return ("tender results",doc[1])
    question=re.fullmatch(r"what (?:is|are) (.{2,72})\?\s*(.{20,})",text)
    if question:
        return (("explainer",url.hostname,question[2]),re.sub(r"^(?:an?|the) ","",question[1]))
    company=re.match(r"^([a-z0-9&.-]+ energy) (?:signs|enters|secures|strikes|inks|announces)\b",text)
    if company and re.search(r"data cent(?:er|re)|hyperscaler",text) and re.search(r"\d\s*gw\b",text):
        return ("power agreement",company[1])
    return None


def _features(row, policy):
    title = row.get("title","")
    key, _ = identify(row)
    rule, cited, source = references(row,policy)
    words = signature(title)
    terms = set(words)
    for term in words:
        if re.fullmatch(r"[\u4e00-\u9fff]{3,}",term):
            terms.update(term[i:i+2] for i in range(len(term)-1))
    models = {m[1]+"-"+m[2].replace(" ","-") for m in VERSION.finditer(normalize(title))}
    if "claude" in terms:
        models.update("claude "+tier+"-"+version for tier,version in
                      re.findall(r"\b(opus|haiku|sonnet) (\d+(?:\.\d+)*)",normalize(title)))
    # Keep e.g. family variant numbers and quantities, while rejecting a shared year as a match.
    products = [m[1]+m[2] for m in re.finditer(r"(?<![a-z0-9])([a-z]{1,8})[ -]?(\d{3,5}[a-z]*)(?![a-z0-9])",normalize(title))
                if not re.fullmatch(r"(19|20)\d\d",m[2]) and m[1] not in {"ces","dec","gair","jan","year","since","from"}]
    hints=set()
    # Broad subject clues are available only to candidate retrieval, not to automatic joins.
    if terms & {"growth","revenue","valuation","ipo","costs"}:
        hints.add("topic:finance")
    if terms & {"detect","evading","monitoring","oversight"}:
        hints.add("topic:oversight")
    if terms & {"safety","misbehavior","safeguards"}:
        hints.add("topic:safety")
    # Verified bilingual titles provide retrieval cues. A translation alone never
    # merges two events. Original version, action and citation checks still apply.
    translated=set(signature(row.get("title_en",""))) if row.get("news_level") in ("E1","E2","E3") else set()
    anchors={w for w in terms|translated if len(w)>2 and w not in
             {"company","news","chip","agent","platform","tool","release","year","2026","2027"}}
    resources = {canonical(url) for url in cited}
    resources.update(identifiers(title))
    u = canonical(row["url"])
    if u.startswith(("arxiv.org/abs/","github.com/","huggingface.co/")):
        resources.add(u)
    return dict(series=_series(row),key=rule.get("key",key), fixed=bool(rule or row.get("event_key")), title=normalize(title),
                terms=terms, anchors=anchors, hints=hints, words=words, models=models, products=products[:1], url=u,
                reference=canonical(source) if source else "", resources=resources, action=row["action"],
                date=instant(row["published_at"]).timestamp(), row=row)


def _pairs(rows, policy):
    """Bounded inverted lookup. Historical overrides and URL matches are handled separately."""
    index=defaultdict(list)
    for r in sorted(rows,key=lambda r:(instant(r["published_at"]),r["id"])):
        item=_features(r,policy)
        keys=item["terms"] | item["anchors"] | item["models"] | item["resources"] | item["hints"] | {item["url"]}
        if item["reference"]:
            keys.add(item["reference"])
        seen=set()
        for token in sorted(keys):
            bucket=index[token]
            for peer in reversed(bucket):
                other=peer["row"]["id"]
                if other in seen:
                    continue
                seen.add(other)
                days=abs(item["date"]-peer["date"])/86400
                common=item["terms"] & peer["terms"]
                shared=item["resources"] & peer["resources"]
                ref=item["reference"] and item["reference"] in (peer["url"],peer["reference"])
                ref=ref or peer["reference"] and peer["reference"]==item["url"]
                if days>7 and not ((shared or ref) and days<=60):
                    continue
                context=item["hints"] & peer["hints"]
                if shared or ref or len(item["anchors"] & peer["anchors"])>=3 or (item["models"] & peer["models"]) or len(common)>=2 or common and len(context)>=2:
                    yield peer,item,common,shared,bool(ref),days
            bucket.append(item)
            if len(bucket)>64:
                del bucket[0]


def _conflict(a,b):
    left,right=a.get("series"),b.get("series")
    if left and right and left[0]==right[0] and left[1]!=right[1] and a["url"]!=b["url"]:
        return True
    if any(re.search(r"早报|晚报|周报|盘点|周榜|\broundup\b|\bweekly digest\b|\btop \d+\b|\b(?:ep(?:isode)?|game) #?\d+\b",item["title"])
           for item in (a,b)) and a["title"]!=b["title"]:
        return True
    if a["action"] in NOTICES or b["action"] in NOTICES:
        return True
    if a["models"] and b["models"] and a["models"]!=b["models"]:
        return True
    if a["products"] and b["products"] and a["products"]!=b["products"]:
        return True
    if a["resources"] and b["resources"] and not a["resources"] & b["resources"]:
        # A paper and its later code/weights may live on different platforms. A shared
        # model mention cannot reconcile two different papers or two different repos.
        types=lambda f:{x.split("/",1)[0] if x.startswith(("github.com/","huggingface.co/")) else "paper"
                        for x in f["resources"]}
        if types(a) & types(b) or not a["models"] & b["models"]:
            return True
    for one,other in (("mobile","desktop"),("rumor","release"),("rumour","release")):
        if (one in a["terms"]-b["terms"] and other in b["terms"]) or (one in b["terms"]-a["terms"] and other in a["terms"]):
            return True
    return False


def _evidence(a,b,common,shared,ref,days,decision=None):
    if _conflict(a,b) or (a["fixed"] and b["fixed"] and a["key"]!=b["key"]):
        return None
    if decision and decision.get("outcome")=="different":
        return None
    same_version=bool(a["models"] & b["models"])
    step=b["action"] if b["action"] in STEPS and b["action"]!=a["action"] else None
    if ref or (shared and (len(common)>=2 or step and (same_version or len(shared)>1))):
        return ("source citation" if ref else "research identifier",.99,step)
    if same_version and step and a["row"].get("source_type")=="official" and b["row"].get("source_type")=="official" and (
            urlsplit(a["row"]["url"]).hostname==urlsplit(b["row"]["url"]).hostname and
            all(x["row"].get("news_level") in ("E2","E3") for x in (a,b))):
        return ("official version + milestone",.98,step)
    # A high confidence number never turns two tutorials, a shared vendor or a
    # pair of generic topic words into an event. Require independently matching facts.
    same_feed=a["row"].get("sources") and a["row"].get("sources")==b["row"].get("sources")
    if same_feed and a["title"]!=b["title"] and any(
            re.search(r"^(?:run|build|centralize|reduce|fine[- ]tune|learn|use|how to|around the)\b",x["title"])
            for x in (a,b)):
        return None
    if decision and decision.get("outcome") in ("same","update"):
        confidence=decision.get("confidence",0)
        names=lambda x:set(w.casefold() for w in re.findall(r"\b[A-Z][A-Za-z0-9]{2,}\b",x["row"]["title"]))
        named_pair=len(names(a) & names(b))>=2 and decision["outcome"]=="same"
        grounded=shared or named_pair or len(a["anchors"] & b["anchors"])>=4 or (len(common)>=3 and len(common-{"release","agent","platform","tool"})>=3)
        strong_version=same_version and len(common)>=4
        if grounded and (.92<=confidence<=1 or strong_version and .90<=confidence<=1):
            verified=step or (b["action"] if b["action"]=="release" and a["action"]=="preview" else None)
            return ("semantic + anchors",round(confidence,3),verified if decision["outcome"]=="update" else None)
    if a["fixed"] or b["fixed"]:
        return None
    if a["action"]!=b["action"] and (a["action"] in STEPS or b["action"] in STEPS):
        return None
    if a["title"]==b["title"] and (len(a["words"])>=4 or len(a["terms"])>=8):
        return ("identical headline",1,None)
    if same_version and a["action"]==b["action"]=="release" and not any(
            re.search(r"\b(?:powered by|uses?|using|with|built on|integrates?)\b.{0,18}"+re.escape(m.split("-")[0])+r"\b",f["title"])
            for f in (a,b) for m in f["models"]):
        return ("version + action",.98,None)
    union=a["terms"] | b["terms"]
    similar=len(common)/max(1,len(union))
    if len(common)>=5 and similar>=.8 and days<=3:
        return ("headline overlap",round(similar,3),None)
    literal=set(a["words"]) & set(b["words"])
    if same_version and not a["action"] and not b["action"]:
        return None
    dates=re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d\d?)\b")
    if dates.search(a["title"]) and dates.search(b["title"]) and dates.findall(a["title"])!=dates.findall(b["title"]):
        return None
    if len(literal)>=6 and similar>=.55:
        return ("shared claim",.93,None)
    if days<=2 and len(common)>=4:
        # A generic vendor, a family or a single numeric version is not enough.
        distinct=common-{"release","openai","google","anthropic","microsoft","apple","amazon",
                         "china","nvidia","claude","gemini","gpt","agent","platform","chip","2026","2027"}
        if len(distinct)>=3 and len(literal)>=3 and (similar>=.40 or len(literal)>=5 and similar>=.26):
            return ("entity + facts",.91,None)
        if a["products"] and a["products"]==b["products"] and len(distinct)>=3 and similar>=.15 and (
                a["products"][0] in literal or len(literal)>=4):
            return ("product + facts",.94,None)
    return None


def candidates(reports, policy, history=False):
    """Rank only non-obvious, grounded pairs for the separately budgeted semantic pass."""
    proposed=[]
    cached={frozenset((r["left"],r["right"])) for r in policy.get("semantic",[])}
    frequency=Counter(t for r in reports for t in set(signature(r.get("title",""))))
    for a,b,common,shared,ref,days in _pairs(reports,policy):
        ids=(a["row"]["id"],b["row"]["id"])
        events=tuple(sorted(r["row"].get("event") or r["row"]["id"] for r in (a,b)))
        if events[0]==events[1] and a["row"].get("reports"):
            continue
        if frozenset(ids) in cached or a["url"]==b["url"] or a["key"]==b["key"]:
            continue
        if _conflict(a,b) or a["fixed"] and b["fixed"] or _evidence(a,b,common,shared,ref,days):
            continue
        context=len(a["hints"] & b["hints"])
        anchors=a["anchors"] & b["anchors"]
        overlap=(len(common)+context)/max(1,min(len(a["terms"]),len(b["terms"])))
        if not (ref or shared or len(anchors)>=3 or a["models"] & b["models"] or len(common)+context>=2 and overlap>=.12):
            continue
        rare=sum(1/max(2,frequency[t]) for t in common if frequency[t] and len(t)>2)
        bilingual=bool(re.search("[一-龥]",a["title"]))!=bool(re.search("[一-龥]",b["title"]))
        local=sum(t[0]>="一" and len(t)==2 for t in common)>=2
        weight=(overlap+min(.7,len(anchors)*.12)+bool(shared)+bool(ref)+.2*bool(a["models"] & b["models"])+min(1,rare)
                +.1*(a["fixed"] or b["fixed"])+.16*bilingual+.3*local+.15*context-.035*days)
        archived=history and all(r["row"].get("_restored") for r in (a,b))
        proposed.append((weight,*ids,events,archived))
    # Adjudicate at most one lead pair per candidate cluster pair. In a backfill reserve
    # part of the queue for the archive so a burst of fresh feeds cannot starve it.
    chosen=set()
    old,new=[],[]
    for _,l,r,events,archived in sorted(proposed,reverse=True):
        if events not in chosen:
            chosen.add(events)
            (old if archived else new).append((l,r))
    return (old[:64]+new+old[64:])[:(400 if history else 40)]


def _anchor(row):
    return instant(row.get("first_seen_at") or row["published_at"]),row["id"]


def assign(reports,policy):
    """Apply explicit decisions first and prevent transitive joins across conflicting anchors."""
    rows=sorted(reports,key=_anchor)
    features={r["id"]:_features(r,policy) for r in rows}
    groups,keys,urls,fixed={}, {}, {}, {}
    decisions={frozenset((r["left"],r["right"])):r for r in policy.get("semantic",[])}
    for r in rows:
        uid=r["id"]
        f=features[uid]
        rule,cited,reference=references(r,policy)
        source=(r.get("sources") or [r.get("source","")])[0]
        info=policy.get("sources",{}).get(source,{})
        org=r.get("origin") or info.get("org") or {"google":"Google","deepmind":"Google","mit":"MIT",
            "hf_blog":"Hugging Face"}.get(source) or urlsplit(r["url"]).hostname
        role=r.get("source_type") or info.get("source_type") or info.get("editorial") or "unknown"
        key=f["key"]
        reason="review" if f["fixed"] else "individual"
        if f["fixed"]:
            fixed[key]=True
        else:
            previous=urls.get(f["url"])
            if previous and not _conflict(f,features[previous]):
                key, reason=keys[previous],"canonical URL"
            elif key in groups:
                # Reused announcement URL, different version or distant repeat.
                key+=":"+uid
            urls[f["url"]]=uid
        r["attribution"]=dict(org=org,role=role,by=reason,confidence=1,reference=reference,
                              copy=rule.get("copy"),step=rule.get("step"))
        if cited:
            r["attribution"]["cited"]=cited
        groups.setdefault(key,[]).append(r)
        keys[uid]=key
    for a,b,common,shared,ref,days in _pairs(rows,policy):
        u,v=a["row"]["id"],b["row"]["id"]
        left,right=keys[u],keys[v]
        if left==right or left in fixed and right in fixed:
            continue
        decision=decisions.get(frozenset((u,v)))
        match=_evidence(a,b,common,shared,ref,days,decision)
        if not match:
            continue
        if any(_conflict(features[x["id"]],features[y["id"]]) or
               decisions.get(frozenset((x["id"],y["id"])),{}).get("outcome")=="different"
               for x in groups[left] for y in groups[right]):
            continue
        if right in fixed or left not in fixed and _anchor(groups[right][0])<_anchor(groups[left][0]):
            left,right=right,left
        reason,score,step=match
        if step:
            b["row"]["attribution"]["step"]=step
        for x in groups.pop(right):
            keys[x["id"]]=left
            if x["attribution"]["by"]=="individual":
                x["attribution"].update(by=reason,confidence=score)
            groups[left].append(x)
    for entries in groups.values():
        urls,titles={},{}
        for r in sorted(entries,key=lambda r:(instant(r["published_at"]),r["id"])):
            f=features[r["id"]]
            seen=urls.get(f["url"]) or titles.get(f["title"])
            if seen:
                r["attribution"]["copy"]=seen
            urls.setdefault(f["url"],r["id"])
            if len(f["words"])>=4 or len(f["terms"])>=8:
                titles.setdefault(f["title"],r["id"])
    return groups


def archival(row):
    return bool(row.get("backfill") or row.get("ingestion_mode") in ("backfill","recovery"))


def historical_report(row):
    return archival(row) or bool(row.get("first_seen_at") and
        (instant(row["first_seen_at"])-instant(row["published_at"])).total_seconds()>=86400)


def layered_groups(reports, policy):
    """Only attach historical evidence after resolving the independent live clusters."""
    live=[r for r in reports if not archival(r)]
    history=[r for r in reports if archival(r)]
    if not history or not live:
        return assign(reports,policy)
    buckets=assign(live,policy)
    past=assign(history,policy)
    # Historical records must not bridge two live clusters, evict peers from
    # their bounded retrieval buckets or win the first-copy decision.
    owner={r["id"]:key for source in (buckets,past) for key,group in source.items() for r in group}
    links=defaultdict(set)
    urls=defaultdict(set)
    features={r["id"]:_features(r,policy) for r in reports}
    decisions={frozenset((x["left"],x["right"])):x for x in policy.get("semantic",[])}
    for r in live:
        urls[canonical(r["url"])].add(owner[r["id"]])
    for key,items in past.items():
        if key in buckets:
            links[key].add(key)
        for row in items:
            links[key].update(urls.get(canonical(row["url"]),()))
    for a,b,common,shared,ref,days in _pairs(reports,policy):
        if archival(a["row"])==archival(b["row"]):
            continue
        left,right=a["row"]["id"],b["row"]["id"]
        if _evidence(a,b,common,shared,ref,days,decisions.get(frozenset((left,right)))):
            old,new=(left,right) if archival(a["row"]) else (right,left)
            links[owner[old]].add(owner[new])
    for key,items in past.items():
        choices=links[key]
        # Explicit editorial bindings have the same precedence as in assign().
        # Never let a weaker model vote split an already reviewed group.
        reviewed=key in buckets and all(features[x["id"]]["fixed"] and features[x["id"]]["key"]==key
                                       for x in items) and any(features[x["id"]]["fixed"]
                                       and features[x["id"]]["key"]==key for x in buckets[key])
        target=key if reviewed else next(iter(choices)) if len(choices)==1 else None
        if target and (reviewed or not any(_conflict(features[a["id"]],features[b["id"]]) or
                decisions.get(frozenset((a["id"],b["id"])),{}).get("outcome")=="different"
                for a in items for b in buckets[target] if not archival(b))):
            buckets[target].extend(items)
        else:
            buckets[key if key not in buckets else key+":"+items[0]["id"]]=items
    return buckets


def ranking(rows,hours=24):
    """One entry per eligible event. Limit stand-alone market stories, never pad the chart."""
    pool=sorted((x for x in rows if x.get("eligible") and x.get("news_level")!="E0"
                 and x["reports"][0]==x["id"] and x.get("heat",{}).get(str(hours)) is not None),
                key=lambda x:(-x["heat"][str(hours)],-instant(x["event_at"]).timestamp(),x["id"]))
    seen=set()
    markets=0
    result=[]
    for row in pool:
        if row["event"] in seen:
            continue
        if market_only(row):
            if markets>=3:
                continue
            markets+=1
        result.append(row)
        seen.add(row["event"])
        if len(result)==10:
            break
    return result


def market_only(row):
    if "live_market" in row:
        return row["live_market"]
    tags=set(row.get("sections",[]))
    return "财经市场" in tags and tags<={"财经市场","产业动态"}


def measure(entries,stamp,hours,window,advances,reactions,weights):
    """A time-decayed score independent of the academic rating and of paid analysis."""
    now=instant(stamp)
    def age(x):
        return (now-instant(x["published_at"])).total_seconds()/3600
    active=[r for r in entries if 0<=age(r)<window and not r["attribution"]["copy"] and not r.get("backfill")]
    org=lambda r:r["attribution"]["org"].casefold()
    chains={org(r) for r in active}
    recent=len({org(r) for r in active if age(r)<24}-
               {org(r) for r in active if age(r)>=24})
    coverage=len(chains)
    roles={r["attribution"]["role"] for r in active}
    official=bool(roles & {"official","research"})
    technical=any(r.get("directions") or r.get("domains") or r["attribution"].get("cited") for r in active)
    # Every factor is bounded. Syndication and parallel feeds cannot inflate the velocity.
    factors=dict(coverage=min(1,coverage**.5*.55),velocity=min(recent/3,1),
                 authority=1 if official else .75 if "media" in roles else .55,
                 community=min(1,max(0,reactions)),
                 progress=min(1,len([r for r in advances if r in active])/2),
                 research=1 if technical else .5 if any(r.get("beats") for r in active) else 0,
                 platforms=min(1,(max(0,len(roles-{"unknown"})-1)+int(bool(reactions)))/2),
                 # Preserve historical scoring config for snapshot replay.
                 growth=min(len({org(r) for r in active if age(r)<=6})/3,1),
                 freshness=2**(-2*max(hours,0)/window))
    decay=2**(-max(hours,0)/window)
    rumor=any(r.get("nature") in ("rumor","unverified","传闻","待核实","未证实消息") for r in active)
    if rumor and not official:
        decay*=.5
    reliable=any(r.get("news_level") in ("E2","E3") and r["attribution"]["role"] in ("official","research")
                 and r.get("action") in STEPS | {"release"} for r in active)
    cap=100 if coverage>1 else 55 if reliable else 40
    if active and all(r.get("news_level")=="E0" for r in active):
        cap=min(cap,20)
    points={k:factors[k]*weight for k,weight in weights.items()}
    scale=min(decay,cap/max(1,sum(points.values())))
    parts={k:round(v*scale,2) for k,v in points.items()}
    score=round(sum(parts.values()),2)
    if score>cap:
        first=max(parts,key=parts.get)
        parts[first]=round(parts[first]-(score-cap),2)
        score=cap
    return (score if 0<=hours<window and coverage else None),parts,recent


def sample(entries,stamp,heat,chains,advances,discussions):
    # Retain real observations, coalescing dense retries and thinning older history.
    head=entries[0]
    observed=instant(stamp)
    points={}
    for p in head.get("samples",[]):
        age=(observed-instant(p[0])).total_seconds()
        if 0<=age<=720*3600:
            bucket=300 if age<86400 else 3600 if age<259200 else 21600
            points[bucket,int(instant(p[0]).timestamp())//bucket]=p
    if heat.get("720") is not None:
        key=300,int(observed.timestamp())//300
        if key not in points or instant(points[key][0])!=observed:
            points[key]=[stamp,heat["720"],chains,len(entries),len(advances),len(discussions)]
        # Historical six-field samples describe the long series only. Never infer a daily score.
        if heat.get("24") is not None and len(points[key])==6:
            points[key]=points[key]+[heat["24"]]
    head["samples"]=sorted(points.values(),key=lambda p:instant(p[0]))[-448:]


def group(reports, stamp, policy=None, community=()):
    policy = policy or {"windows":[24,72,168,720]}
    for row in reports:
        # A historical import is never new activity, even if its database id is new.
        if historical_report(row):
            row["backfill"]=True
    buckets = layered_groups(reports,policy)
    historical={r["id"] for r in reports if archival(r)}
    active_ids={"event-"+digest(k) for k in buckets}
    # If a historical cluster is split, map its permalink to the earliest surviving report.
    redirects={key:uid for key,uid in policy.get("legacy_events",{}).items() if key not in active_ids}
    for x in sorted(reports,key=_anchor):
        former=[x["event"]] if x.get("reports") and x.get("event") else []
        for previous in [*former,*x.get("event_aliases",[])]:
            if previous not in active_ids:
                redirects.setdefault(previous,x["id"])
    notices = {}
    bound_notices={}
    binding=lambda x:policy.get("bindings",{}).get(x["id"],{}).get("key") or x.get("event_key")
    for x in reports:
        x.pop("event_notice",None)
        key,origin = identify(x)
        if binding(x) and x.get("action") in ("withdrawal","correction"):
            bound_notices.setdefault((origin,binding(x)),[]).append(x)
        if x.get("signal") and x.get("action") in ("withdrawal","correction"):
            notices.setdefault((origin,x["signal"]),[]).append(x)
    # Flag the linked release, never collapse different actions, dates or publishers.
    for x in reports:
        if x.get("action") not in ("withdrawal","correction") and (binding(x) or
                x.get("action")=="release" and x.get("signal")):
            origin=identify(x)[1]
            linked=bound_notices.get((origin,binding(x)),[])+notices.get((origin,x.get("signal")),[])
            candidates=[n for n in linked
                        if instant(n["published_at"])>=instant(x["published_at"])]
            if candidates:
                x["event_notice"]=max(candidates,key=lambda n:instant(n["published_at"]))["id"]
    for key, entries in buckets.items():
        entries.sort(key=lambda x:(archival(x),instant(x["published_at"]),x["id"]))
        active=[x for x in entries if not archival(x)]
        evidence=active or entries
        origins = {x["attribution"]["org"].casefold() for x in entries if not x["attribution"]["copy"]}
        for x in entries:
            x["attribution"]["role"]="repeat" if x["attribution"]["copy"] else x["attribution"]["role"]
        advances,seen_steps=[],set()
        for x in evidence:
            if x["action"]=="release" and not x["attribution"]["step"] and any(
                    other["action"]=="preview" and instant(other["published_at"])<instant(x["published_at"])
                    for other in evidence):
                x["attribution"]["step"]="release"
            step=x["attribution"]["step"] or (x["id"] if x.get("progress") and x.get("verified") else None)
            if step and not x["attribution"]["copy"] and step not in seen_steps:
                advances.append(x)
                seen_steps.add(step)
        refs={canonical(x["attribution"]["reference"]) for x in entries if x["attribution"]["reference"]}
        event_refs=refs|{canonical(r["url"]) for r in entries}
        member_ids={r["id"] for r in entries}
        joined = [x for x in community if x.get("news") in member_ids or canonical(x["url"]) in event_refs]
        discussions = sorted({x["discussion"] for ev in joined for x in ev["items"] if x.get("discussion")})
        reaction = max([(x["parts"].get("growth") or 0)/20 for x in joined if x["current"]]+[min(1,len(discussions)/5)])
        live_refs={canonical(u) for r in active for u in (r["url"],r["attribution"]["reference"]) if u}
        joined=[hit for hit in joined if not archival(hit) and hit.get("news") not in historical
                and (hit.get("news") in member_ids or canonical(hit["url"]) in live_refs)]
        real=[x for x in advances if not archival(x)]
        last = (real or entries[:1])[-1]
        hours = (instant(stamp)-instant(last["published_at"])).total_seconds()/3600
        disputed = any(x.get("action") in ("withdrawal","correction") or x.get("disputed") or x.get("withdrawn") for x in entries)
        warning=next((x["event_notice"] for x in entries if x.get("event_notice")),None)
        if warning:
            disputed=True
            for x in entries:
                x["event_notice"]=warning
        record = dict(event="event-"+digest(key), reports=[x["id"] for x in entries],
                      chains=len(origins), event_at=last["published_at"], progress=bool(advances))
        record.update(evidence_chains=len(refs) if refs else len(origins),latest_report=evidence[-1]["published_at"], advances=[x["id"] for x in advances],
                      discussions=discussions, publishers=len({u["sources"][0] if u.get("sources") else identify(u)[1] for u in entries}))
        aliases=sorted(k for k,uid in redirects.items() if uid in member_ids)
        if aliases:
            record["event_aliases"]=aliases
        heat,parts = {},{}
        for w in policy.get("periods",policy["windows"]):
            if w==policy.get("window_hours",24):
                recent=[hit for hit in joined if hit.get("seen") and "T" in hit["seen"]
                        and 0<=(instant(stamp)-instant(hit["seen"])).total_seconds()<w*3600]
                activity=max([(hit["parts"].get("growth") or 0)/20 for hit in recent if hit["current"]]+
                             [min(1,len({i["discussion"] for hit in recent for i in hit["items"] if i.get("discussion")})/5)])
            else:
                activity=reaction
            if policy.get("balance"):
                score,points,added=measure(active,stamp,hours,w,real,activity,policy["balance"])
                heat[str(w)]=None if disputed or last.get("backfill") else score
                parts[str(w)]=dict(points=points,reports=sum(not r["attribution"]["copy"] and
                    0<=(instant(stamp)-instant(r["published_at"])).total_seconds()<w*3600 for r in active),chains=len({r["attribution"]["org"].casefold() for r in entries
                    if not r["attribution"]["copy"] and not r.get("backfill")
                    and 0<=(instant(stamp)-instant(r["published_at"])).total_seconds()<w*3600}),hours=round(hours,2),rule=policy["revision"],added=added)
                continue
            independent = {identify(x)[1] for x in active if not x["attribution"]["copy"] and
                           0 <= (instant(stamp)-instant(x["published_at"])).total_seconds() <= w*3600}
            parts[str(w)] = dict(chains=len(independent),hours=round(hours,2),rule=policy.get("revision","8.9-1"))
            heat[str(w)] = None if disputed or not independent else attention(hours, w, len(independent),
                                                         last.get("progress",0) if advances else 0,
                                                         weights=policy.get("weights"))
        sample(evidence,stamp,heat,len({r["attribution"]["org"].casefold() for r in evidence
               if not r["attribution"]["copy"]}),advances,{i["discussion"] for hit in joined for i in hit["items"] if i.get("discussion")})
        for x in entries:
            x.pop("event_aliases",None)
            x.update(record, heat=heat,heat_parts=parts)
            history = x.get("heat_history",{})
            if any(value is not None for value in heat.values()):
                history[stamp[:10]] = heat
            x["heat_history"] = {k:history[k] for k in sorted(history)[-31:]}
    return reports


def identifiers(text):
    """Retain exact public identifiers only, never a model guess."""
    ids=set()
    for match in re.finditer(r"(?i)\b10\.\d{4,9}/[-._;()/a-z0-9]+|(?<!\d)\d{4}\.\d{4,5}(?:v\d+)?(?!\d)",text):
        value=match[0].casefold().rstrip(".,;")
        if re.match(r"^\d{4}\.",value):
            ids.add(re.sub(r"v\d+$","",value))
        else:
            ids.add(value)
    return ids


def related(rows):
    """Resolve verified links both ways. A name mention alone stays a candidate."""
    papers=[p for p in rows if p["kind"]=="paper" and p.get("status")!="notice"]
    index=defaultdict(list)
    names=defaultdict(list)
    for r in rows:
        r.pop("links",None)
    for p in papers:
        for key in ("arxiv_id","doi"):
            if p.get(key):
                index[p[key].casefold()].append((p,key))
        if p.get("repository"):
            index[canonical(p["repository"])].append((p,"repository"))
        for card in p.get("cards",[]):
            if card.get("url") and card.get("relation")=="cites":
                index[canonical(card["url"])].append((p,"card"))
        for name in p.get("models",[]):
            if len(name)>=5 and re.search(r"(?<!\w)"+re.escape(name.casefold())+r"(?!\w)",p["title"].casefold()):
                names[name.casefold()].append(p)
    def add(x,y,why):
        x.setdefault("links",[]).append({"id":y["id"],"by":why})
        y.setdefault("links",[]).append({"id":x["id"],"by":why})
    for n in (r for r in rows if r["kind"]=="news"):
        refs=[n["url"],*n.get("attribution",{}).get("cited",[])]
        keys=identifiers(n["title"])
        for u in refs:
            url=canonical(u)
            keys.add(url)
            if url.startswith(("arxiv.org/abs/","doi.org/")):
                keys.update(identifiers(url))
        linked=set()
        for k in sorted(keys):
            for p,why in index.get(k,[]):
                if p["id"] not in linked:
                    add(n,p,why)
                    linked.add(p["id"])
        title=n["title"].casefold()
        count=0
        for name,items in names.items():
            if count>=4:
                break
            if name in title and re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",title):
                for p in items:
                    if p["id"] not in linked and count<4:
                        add(n,p,"mention")
                        linked.add(p["id"])
                        count+=1
