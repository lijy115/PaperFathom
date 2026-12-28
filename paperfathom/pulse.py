"""Public counters only. Native observations remain separate from paper assessment."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, urlopen
import json
import math
import re
import time

from .catalog import digest
from .classifier import ROOT, load_rules
from .ai import read_checked, write_checked
from .publisher import encode

TOPICS = {
    "H01": ("人工智能","AI",r"\bai\b|machine.learning|deep.learning|artificial intelligence|neural|transformer"),
    "H02": ("大语言模型","LLMs",r"llm|language.model|gpt|qwen|llama|gemini|claude|deepseek|mistral"),
    "H03": ("多模态","Multimodal",r"multimodal|vision.language|image.to.text|\bvlm\b"),
    "H04": ("计算机视觉","Vision",r"computer.vision|image|video|object.detection|segmentation|diffusion"),
    "H05": ("世界模型","World models",r"world.model|world.simulat|animating worlds"),
    "H06": ("机器人与具身智能","Robotics",r"robot|embodied|autonomous.driving|physical.ai|humanoid"),
    "H07": ("工业智能","Industry",r"manufactur|industrial|factory|digital.twin|automation|omniverse"),
    "H08": ("芯片与算力","Compute",r"\b(?:gpu|cpu|npu)s?\b|inference|chip|semiconductor|cuda|accelerator|tensorrt|data.cent[er]{2}|supercomput"),
    "H09": ("开源项目","Open projects",r"open.source|github|open.weight"),
    "H10": ("AI 开发工具","AI tools",r"agent|copilot|codex|coding|langchain|mcp\b|fine.tun"),
    "H11": ("医学人工智能","Medical AI",r"medical|radiology|healthcare|clinical|biomed|pathology|mri\b"),
    "H12": ("遥感与空间科技","Space & Earth",r"satellite|earth.observation|spacecraft|remote.sensing|geospatial|hyperspectral|nasa"),
    "H13": ("科技企业","Companies",r"partnership|acqui[rs]|anthropic|openai|microsoft|google|meta.ai|amazon|aws\b"),
    "H14": ("新模型与数据集","Models & data",r"model|dataset|benchmark|weights"),
    "H15": ("软件工程","Software",r"programming|software|database|compiler|linux|python|developer|javascript|rust\b|debugging|browser"),
    "H16": ("前沿科学与技术","Science",r"science|quantum|physics|research|simulation|telescope|algorithm|mathematics"),
}
AXES = dict(H03="A02",H04="A01",H05="A03",H06="A08",H08="A09",H11="B02",H12="B03")
UNIT = {"GitHub":("Stars","Forks"),"Hugging Face":("Likes","Downloads"),"Hacker News":("Points","Comments")}
NETWORK = (OSError, HTTPException, ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError)


LOCAL = dict(H01=r"人工智能|深度学习|神经网络|AI[技术算产公应用模芯助]",H02=r"大模型|语言模型",H03="多模态",H04="计算机视觉|图像生成|视频生成",H05="世界模型",H06="机器人|自动驾驶|具身智能",H07="工业自动化|智能制造",H08="芯片|半导体|算力|加速器|光刻机|数据中心",H09="开源",H11="医学影像|医疗AI",H12="卫星|遥感|航天",H14="数据集|基准测试")
TOPICS.update({k:(zh,en,exp+"|"+LOCAL.get(k,"(?!)")) for k,(zh,en,exp) in TOPICS.items()})
TOPICS["H17"]=("技术政策","Tech policy",r"regulat(?:or|ion)|legislation|antitrust|监管|反垄断")


def classify(value):
    return [k for k,(_,_,pattern) in TOPICS.items() if re.search(pattern,value,re.I)]


def industry(title, source, media=False, release=False):
    labels=classify(title)
    if release:
        labels=["H09"]
    if not labels or re.search(r"holiday|gift guide|black friday|sweepstakes|gaming|year in review|"
        r"e[- ]?book|webinar|customer story|financial (results|management)|stock (price|market)|"
        r"procurement|sponsored|coupon|save \$|deals? (?:on|of)|giveaway|广告|限时|优惠|抽奖|补贴价|优惠券|财报|报名|培训班",title,re.I):
        return None
    if not set(labels)-{"H13","H15","H16","H17"} and not re.search(r"quantum|openai|anthropic|量子",title,re.I):
        return None
    if source=="aws" and re.search(r"migrat|how .+ (?:uses?|built)|accounts?|business|tutorial|step.by.step|pricing|invoices?", title,re.I):
        return None
    primary=next((k for k in ("H07","H06","H08","H11","H12","H05","H03","H10","H04","H02") if k in labels),labels[0])
    kind="媒体报道" if media or source=="spectrum" else ("机构评论" if re.match(r"How |Why |What ",title) else
          "厂商产品动态" if source in ("aws","nvidia","github_blog") else "机构发布")
    return kind+" · "+TOPICS[primary][0]


def iso(epoch):
    return datetime.fromtimestamp(epoch,timezone.utc).isoformat(timespec="seconds")


def timestamp(value):
    when=datetime.fromisoformat(value.replace("Z","+00:00"))
    if not when.tzinfo:
        raise ValueError("unknown timezone")
    return int(when.timestamp())


def get(url):
    req=Request(url,headers={"User-Agent":"PaperFathom/1.6 (+https://github.com/lijy115/PaperFathom)"})
    for attempt in range(2):
        try:
            with urlopen(req,timeout=9) as response:
                return json.loads(response.read(3_000_000))
        except (OSError,HTTPException) as exc:
            if attempt or getattr(exc,"code",500)<500:
                raise
            time.sleep(1)


def clean(value,limit=160):
    return " ".join(str(value or "").split())[:limit]


def canonical(url):
    p=urlsplit(url)
    if (p.scheme!="https" or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}",p.netloc)
            or re.search(r'[\x00-\x20\\<>"\x7f]',url) or len(url)>420):
        raise ValueError("origin")
    if p.query and not (p.netloc=="news.ycombinator.com" and re.fullmatch("id=[0-9]+",p.query)):
        raise ValueError("query")
    return url.split("#")[0].rstrip("/")


def github(topic, recent, fetch=get):
    query=urlencode(dict(q="topic:"+topic+" archived:false fork:false",sort="updated" if recent else "stars",per_page=7))
    items=fetch("https://api.github.com/search/repositories?"+query)["items"]
    for i,r in enumerate(items):
        # Bounded discovery samples. Longitudinal comparisons require repeated observations.
        if r["private"] or r.get("archived") or r.get("fork"):
            continue
        name=r["full_name"]
        tags=r.get("topics",[])[:12]
        row=dict(platform="GitHub",kind="repo",title=name,url=r["html_url"],owner=name.split("/")[0],
                 language=r.get("language"),license=(r.get("license") or {}).get("spdx_id"),
                 created=r["created_at"],updated=r.get("pushed_at") or r["created_at"],
                 tags=tags,description=clean(r.get("description")),counts=[r["stargazers_count"],r["forks_count"]])
        if i<2 and re.fullmatch(r"[\w.-]+/[\w.-]+",name):
            try:
                release = fetch("https://api.github.com/repos/"+name+"/releases/latest")
                row.update(release=clean(release["tag_name"]),released=release["published_at"],release_url=canonical(release["html_url"]))
            except NETWORK:
                pass
        yield row


def hub(group, recent, fetch=get):
    order="createdAt" if recent else "trendingScore"
    query=urlencode(dict(sort=order,direction=-1,limit=10,full="true"))
    for r in fetch("https://huggingface.co/api/"+group+"?"+query):
        if r.get("private") or r.get("disabled"):
            continue
        name=r["id"]
        if not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)?",name):
            continue
        tags=r.get("tags") or []
        def tag(prefix):
            return next((t[len(prefix):] for t in tags if t.startswith(prefix)),None)
        count=(r.get("safetensors") or {}).get("total")
        yield dict(platform="Hugging Face",kind=group,title=name,owner=name.split("/")[0] if "/" in name else r.get("author"),
                   url="https://huggingface.co/"+("" if group=="models" else group+"/")+name,
                   created=r.get("createdAt"),updated=r.get("lastModified") or r.get("createdAt"),
                   counts=[r.get("likes"),r.get("downloads")],license=tag("license:"),params=count,
                   task=r.get("pipeline_tag") or r.get("sdk"),tags=[clean(t,45) for t in tags if ":" not in t][:10],
                   arxiv=tag("arxiv:"))


def hn_item(r):
    if r.get("type")!="story" or r.get("deleted") or r.get("dead") or not classify(r.get("title","")):
        return None
    discussion="https://news.ycombinator.com/item?id="+str(int(r["id"]))
    try:
        link=canonical(r.get("url") or discussion)
    except ValueError:
        link=discussion
    return dict(platform="Hacker News",kind="story",title=clean(r["title"]),url=link,discussion=discussion,
                created=iso(r["time"]),updated=iso(r["time"]),counts=[r.get("score"),r.get("descendants")])


def stories(feed,fetch=get):
    api="https://hacker-news.firebaseio.com/v0/"
    ids=fetch(api+feed+"stories.json")[:14]
    def one(num):
        try:
            return hn_item(fetch(api+"item/"+str(int(num))+".json") or {})
        except NETWORK:
            return False
    with ThreadPoolExecutor(4) as pool:
        items=list(pool.map(one,ids))
    if not ids or all(r is False for r in items):
        raise ValueError("feed unavailable")
    yield from (r for r in items if r)


FIELDS=set("""platform kind title url owner language license created updated tags description counts
           release released release_url params task arxiv discussion""".split())


def validate(row):
    if (set(row)-FIELDS or not row.get("created") or row["platform"] not in UNIT or row["kind"] not in ("repo","models","spaces","datasets","story")
            or not row["title"] or len(row["counts"])!=2 or not all(c is None or type(c) is int and 0<=c<=10**12 for c in row["counts"])):
        raise ValueError("observation fields")
    for k in ("url","discussion","release_url"):
        if k in row:
            canonical(row[k])
    for k in ("created","updated","released"):
        if row.get(k):
            timestamp(row[k])
    for k,v in row.items():
        if k=="params" and (type(v) is not int or v<0):
            raise ValueError("parameter count")
        if v is None or k in ("counts","params"):
            continue
        if not all(isinstance(s,str) and len(s)<=420 for s in (v if k=="tags" else [v])):
            raise ValueError("observation type")
    encode(row)


def observe(state,row,now):
    row={k:v for k,v in row.items() if v is not None}
    validate(row)
    key=digest(row.get("discussion",row["url"]))
    old=state.setdefault(key,dict(first=now,history=[]))
    history=old["history"]
    if history and now<history[-1][0]:
        raise ValueError("clock regression")
    if history and now//3600==history[-1][0]//3600:
        history.pop()
    history.append([now,*row["counts"]])
    # Hourly for two days, then one observation per six hours through the 30-day window.
    slots={(t//(3600 if now-t<172800 else 21600),now-t<172800):[t,x,y] for t,x,y in history if now-t<=32*86400}
    old["history"]=list(slots.values())
    old["row"]={**old.get("row",{}),**row}


def refresh(path,settings,slot=None):
    state=read_checked(path) or dict(samples={},health={})
    slot=int(time.time())//3600 if slot is None else slot
    def run(name,source,interval):
        last=state["health"].get(name,{})
        if slot-last.get("slot",-10000)<interval:
            return
        count=bad=0
        try:
            for row in source():
                try:
                    observe(state["samples"],row,int(time.time()))
                    count+=1
                except NETWORK:
                    bad+=1
            status="partial" if bad else "ok"
        except NETWORK:
            status="partial" if count else "failed"
        print(name,status,count,bad)
        state["health"][name]=dict(slot=slot,checked=iso(time.time()),status=status,count=count,skipped=bad)
    for feed in ("top","new","best","show","ask"):
        run("hn-"+feed,lambda:stories(feed),1)
    topics=settings["github"]
    run("github-watch",lambda:github(topics[0],False),3)
    run("github-core",lambda:github(topics[1+(slot//3)%(len(topics)-1)],False),3)
    run("github-new",lambda:github(topics[(slot//3+3)%len(topics)],True),3)
    for group in ("models","datasets","spaces"):
        run("hf-"+group,lambda:hub(group,False),3)
    run("hf-new",lambda:hub("models",True),6)
    # Keep stable addresses, compact cold series to the most recent verified sample.
    for sample in state["samples"].values():
        if slot*3600-sample["history"][-1][0]>32*86400:
            sample["history"]=sample["history"][-1:]
    if state!=read_checked(path):
        write_checked(path,state)
    print("Community observations",len(state["samples"]))


def change(history,days):
    now,*latest=history[-1]
    target=now-days*86400
    candidate=min(history,key=lambda h:abs(h[0]-target))
    if abs(candidate[0]-target)>3*3600:
        return None
    return dict(hours=round((now-candidate[0])/3600,1),delta=[
        a-b if a is not None and b is not None else None for a,b in zip(latest,candidate[1:])])


def scale(platform,counts,growth=False):
    # Separate saturating scales. Never sum raw reactions across services.
    bounds={"GitHub":(50000,5000),"Hugging Face":(3000,1000000),"Hacker News":(800,400)}
    scores=[min(1,math.log1p(max(0,n))/math.log1p(b/(20 if growth else 1)))
            for n,b in zip(counts,bounds[platform]) if n is not None]
    return round(20*sum(scores)/len(scores),1) if scores else None


def project(path,rows):
    state=read_checked(path)
    news={r["url"].rstrip("/"):r for r in rows if r["kind"]=="news"}
    papers=defaultdict(list)
    for r in rows:
        if r["kind"]=="paper":
            for ref in [r.get("repository"),r.get("arxiv_id"),r.get("url"),*[c["url"] for c in r.get("cards",[])]]:
                if ref:
                    papers[ref.rstrip("/")].append(r["id"])
    health=state.get("health",{})
    if any(not re.fullmatch(r"(?:hn-(?:top|new|best|ask|show)|github-(?:core|watch|new)|hf-(?:models|datasets|spaces|new))",k)
           or set(h)!={"checked","slot","count","skipped","status"} or h["status"] not in {"ok","failed","partial"}
           or not all(type(h[c]) is int for c in ("slot","count","skipped")) for k,h in health.items()):
        raise ValueError("observation health")
    stamp=max([timestamp(h["checked"]) for h in health.values()]+[0])
    groups=defaultdict(list)
    for key,item in sorted(state.get("samples",{}).items()):
        row,h=item["row"],item["history"]
        validate(row)
        if (key!=digest(row.get("discussion",row["url"])) or not h or h[-1][1:]!=row["counts"]
                or any(len(s)!=3 or type(s[0]) is not int or any(x is not None and type(x) is not int for x in s[1:]) for s in h)
                or any(a[0]>=b[0] for a,b in zip(h,h[1:])) or not 0<item["first"]<=h[0][0]):
            raise ValueError("inconsistent sample")
        ref=canonical(row["url"])
        # Keep a discussion URL stable if a later publisher uses a versioned news identity.
        eid="event-"+digest(ref)
        growth={str(n):change(h,n) for n in (1,7,30)}
        rising=len(h)>=3 and all(s[1] is not None for s in h[-3:]) and h[-3][1]<h[-2][1]<h[-1][1] and h[-1][0]-h[-3][0]<=86400
        groups[eid].append(dict(row,first=iso(item["first"]),seen=iso(h[-1][0]),growth=growth,rising=rising))
    result=[]
    for eid,items in groups.items():
        items.sort(key=lambda r:(r["kind"]=="story",r["seen"],r["url"]))
        main=items[0]
        origin=news.get(canonical(main["url"]))
        refs=sorted({s["platform"] for s in items})
        topics=set(classify(" ".join([main["title"],main.get("task",""),*main.get("tags",[])])))
        if main["kind"]=="repo":
            topics.add("H09")
        if main["platform"]=="Hugging Face":
            topics.add("H14" if main["kind"]!="spaces" else "H10")
        links=sorted(set(papers[main["url"]]+papers[main.get("arxiv")]))
        seen=max(x["seen"] for x in items)
        recent=max(filter(None,[main.get("released"),main.get("updated"),main.get("created")]),default=seen)
        age=max(0,(stamp-timestamp(recent))/3600)
        def peak(growth):
            scores=[scale(x["platform"],x["growth"]["1"]["delta"] if growth else x["counts"],growth)
                    for x in items if not growth or x["growth"]["1"]]
            return max((v for v in scores if v is not None),default=None)
        parts=dict(time=round(20/(1+age/24),1),reactions=peak(False),growth=peak(True),
                   spread=min(15,7.5*(len(refs)-1+bool(origin))),source=10 if origin else 6 if main["kind"]!="story" else 2,
                   technology=min(10,5*len(topics)),research=5 if topics & AXES.keys() or links else 0)
        result.append(dict(id=eid,current=0<=stamp-timestamp(seen)<=86400,
                           rid=None if main["kind"]=="story" else "r-"+digest(main["url"]),kind="trending",title=main["title"],url=main["url"],date=recent[:10],
                           first=min(x["first"] for x in items),seen=seen,updated=recent,items=items,
                           platforms=refs,tags=sorted(topics),axes=sorted({AXES[k] for k in topics if k in AXES}),
                           score=round(sum(v or 0 for v in parts.values()),1),parts=parts,
                           papers=links,news=origin["id"] if origin else None,event=origin["event"] if origin else eid))
    result.sort(key=lambda r:(r["score"],r["seen"],r["id"]),reverse=True)
    # Interleave each platform's highest-ranked item before repeating a source.
    queues=defaultdict(list)
    for event in result:
        queues[event["items"][0]["platform"]].append(event)
    result=[e for i in range(max(map(len,queues.values()),default=0))
            for e in sorted((v[i] for v in queues.values() if i<len(v)),key=lambda x:-x["score"])]
    return dict(stamp=iso(stamp) if stamp else None,events=result,health=health,
                topics={k:v[:2] for k,v in TOPICS.items()},units=UNIT)


if __name__=="__main__":
    refresh(ROOT/"data/public/pulse.json",load_rules(ROOT)["sources"]["community"])
