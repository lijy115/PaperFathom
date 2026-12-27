"""Versioned arXiv HTML readings. Never save raw text or imply visual inspection."""
import html
import json
import os
import re
import subprocess
import time
from contextlib import closing
from datetime import datetime
from urllib.request import Request, urlopen

from . import ai
from .pipeline import inspect_text

DIMS=dict(zip(ai.SEVEN,("问题价值","方法创新","技术合理性","实验严谨性","泛化","复现","透明度")))
FAMILIES=(ai.MODEL,ai.SECOND)
KEY="Q-2"


def identity(r):
    code=(r.get("arxiv_id") or "")+(r.get("version") or "")
    if not re.fullmatch(r"\d{4}\.\d{4,5}v[1-9]\d*",code):
        raise ValueError("arxiv version")
    return code


def url(r):
    return "https://arxiv.org/html/"+identity(r)


def cache_key(r):
    return "reading-"+ai.sha(KEY+identity(r)+ai.source_key(r))


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>"," ",text)).split())


def parse(raw,r):
    title=re.search(r"<title>(.*?)</title>",raw,re.S)
    norm=lambda s:re.sub(r"[\W_]","",s.casefold())
    if (not title or norm(clean(title[1]))!=norm(r["title"]) or "arXiv:"+identity(r) not in raw
            or not re.search(r"License:\s+CC BY 4\.0\s*</a>",raw.split('<article',1)[0])):
        raise ValueError("source")
    if not re.search(r'<article\b',raw) or "</article>" not in raw or "\ufffd" in raw:
        raise ValueError("truncated")
    body=raw.split("<article",1)[1].split("</article>",1)[0]
    body=re.split(r'<section\b[^>]+class="ltx_(?:bibliography|appendix)|<div\b[^>]+class="ltx_bibliography',body)[0]
    if 'ltx_ERROR' in body or body.count("<table ")>body.count("</table>"):
        raise ValueError("incomplete")
    body=re.sub(r"<(?:script|style)\b.*?</(?:script|style)>"," ",body,flags=re.S)
    def formula(m):
        alt=re.search(r'\balttext="([^"]*)"',m[0].split(">",1)[0])
        return " "+(alt[1] if alt else clean(m[0]))+" "
    body=re.sub(r"<math\b.*?</math>",formula,body,flags=re.S)
    parts=re.split(r'<section id="(S\d+)" class="ltx_section[^"]*"[^>]*>',body)
    abstract=re.search(r'class="ltx_abstract"[^>]*>(.*?)</div>',parts[0],re.S)
    if not abstract or len(parts)<7:
        raise ValueError("sections")
    sections={"abstract1":clean(abstract[1])}
    tables=[]
    for code,part in zip(parts[1::2],parts[2::2]):
        if code!="S"+str(len(sections)):
            raise ValueError("order")
        ids=re.findall(r'<figure id="([\w.:-]+)" class="ltx_table',part)
        if len(ids)>part.count("</table>"):
            raise ValueError("tables")
        tables.extend(ids)
        part=re.sub(r"</(?:td|th)>"," | ",part)
        part=part.replace("</tr>"," ; ")
        sections[code]=clean(part)
    joined=" ".join(sections.values())
    if (not tables or len(joined)<7000 or not re.search("experiment|evaluation|results",joined,re.I)
            or not re.search("conclu|discussion|limitation|summary"," ".join(list(sections.values())[-3:]),re.I)):
        raise ValueError("incomplete")
    for k,v in sections.items():
        sections[k]=re.sub(r"(?:https?://|www\.)\S+|[\w.+-]+@[\w.-]+\.\w+","[omitted]",v)
        inspect_text(sections[k])
    ai.evidence_blocks(sections)
    return sections,tables


def read(r):
    req=Request(url(r),headers={"User-Agent":"PaperFathom/1 (+https://github.com/lijy115/PaperFathom)"})
    with urlopen(req,timeout=25) as f:
        if f.geturl()!=url(r):
            raise ValueError("redirect")
        return parse(f.read(6_000_000).decode(),r)


def validate(s,r):
    def digest(v):
        return re.fullmatch("[a-f0-9]{64}",v)
    if (set(s)!=set("source_key checked fingerprint tables sections reviews code".split())
            or s["code"]!=identity(r) or s["source_key"]!=ai.source_key(r) or not digest(s["fingerprint"])
            or not datetime.fromisoformat(s["checked"]).tzinfo or not s["tables"] or not 4<=len(s["sections"])<=120
            or any(not re.fullmatch(r"S\d+(?:\.[A-Za-z0-9]+)+",t) for t in s["tables"])
            or list(sorted(s["sections"]))!=sorted(["abstract1"]+["S"+str(n) for n in range(1,len(s["sections"]))])
            or not all(type(n)==int and 12<=n<=88000 for n in s["sections"].values())
            or [v["model"] for v in s["reviews"]]!=list(FAMILIES)):
        raise ValueError("manuscript")
    for v in s["reviews"]:
        if (set(v)!=set("model scores reasons anchors sufficient gap at prompt".split()) or v["prompt"]!=KEY
                or not datetime.fromisoformat(v["at"]).tzinfo or type(v["sufficient"])!=bool
                or any(set(v[k])!=set(DIMS) for k in ("scores","reasons","anchors"))):
            raise ValueError("rubric")
        for k,a in v["anchors"].items():
            if (set(a)!={"section","offset","hash"} or not digest(a["hash"])
                    or type(a["offset"])!=int or not 0<=a["offset"]<s["sections"].get(a["section"],0)
                    or type(v["scores"][k])!=int or not 0<=v["scores"][k]<=5):
                raise ValueError("reference")
        for text in [v["gap"],*v["reasons"].values()]:
            inspect_text(text)
            if len(text)>340 or ai.BANNED.search(text) or not re.search("[一-龥]",text) or re.search(r"[\w.+-]+@[\w.-]+\.\w+",text):
                raise ValueError("unsafe")


def attach(r,cache):
    if not r.get("arxiv_id") or r.get("status") in ("notice","withdrawn","retracted") or r.get("alerts"):
        return
    try:
        entry=cache.get(cache_key(r),{})
    except ValueError:
        return
    if entry.get("state")=="paired":
        study=entry["study"]
        validate(study,r)
        r.update(deep=study,evidence="E2")


def review(job,study,sections,key,b):
    start=time.monotonic()
    model=b["model"]
    b.update(calls=1,open=0)
    try:
        status,reply=ai.call(job["raw"],key)
        if status==200:
            if (not re.fullmatch(re.escape(model)+r"(-\d{4}-\d\d-\d\d)?",reply["model"])
                    or reply.get("service_tier","default") not in ("default","standard")):
                raise ValueError("model")
            charges=ai.meter(reply["usage"],model)
            if charges["amount"]>job["upper"]:
                raise RuntimeError("bound")
            b.update(charges)
            try:
                result=ai.verify_assessment(reply,model,sections,indexed=True,seven=True)
                result["prompt"]=KEY
                for text in [*result["reasons"].values(),result["gap"]]:
                    inspect_text(text)
                    if "@" in text:
                        raise ValueError("email")
                study["reviews"].append(result)
                b.update(accepted=1,reviews=1)
            except (TypeError,ValueError,KeyError,AttributeError,IndexError):
                print("Review held for evidence checks")
        elif status not in (400,401,403,404,422,429):
            raise ValueError("transport")
        else:
            print("Review deferred",status)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ai.HTTPException):
        b["amount"]=b["held"]=job["upper"]
    b.update(elapsed=int(time.monotonic()-start),history=b["amount"],failed=1-b["accepted"])


def process(daily=False,root=ai.ROOT):
    from .classifier import load_rules
    key=os.environ.pop("OPENAI_API_KEY","")
    if not key and daily:
        return
    if not key or os.getenv("GITHUB_REPOSITORY")!="lijy115/PaperFathom" or os.getenv("GITHUB_REF")!="refs/heads/main":
        raise ValueError("trusted runtime required")
    path=ai.ledger_file(root)
    folder=path.parent
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=folder,stderr=subprocess.DEVNULL).decode().strip()
    def persist(msg):
        if git("ls-remote","origin","refs/heads/public-data").split()[0]!=git("rev-parse","HEAD"):
            raise ValueError("stale revision")
        git("add","--","usage.json","reviews.json")
        git("commit","-m",msg)
        git("push","origin","HEAD:public-data")
    git("config","user.name","github-actions[bot]")
    git("config","user.email","41898282+github-actions[bot]@users.noreply.github.com")
    entries=ai.load_ledger(path)
    state=folder/"reviews.json"
    cache=ai.read_checked(state)
    rules=load_rules(root)
    queue=set(rules["watchlist"]["fulltext_queue"])
    with closing(ai.connect(root/"data"/"paperfathom.sqlite3")) as db:
        rows=[json.loads(x[0]) for x in db.execute("SELECT payload FROM entries ORDER BY id")]
    attempted=pairs=0
    day=ai.now()[:10]
    if not "2026-12-27"<=day<="2027-03-27":
        return
    if daily and any(e["day"]==day and e["task"]=="deep" for e in entries):
        return
    rows.sort(key=lambda r:(r["id"] not in queue,r.get("domains")==["B01"],-r.get("level",0)))
    for r in rows:
        if attempted>=(5 if daily else 45) or pairs>=(1 if daily else 12):
            break
        if (r.get("kind")!="paper" or r.get("level",0)<2 or not r.get("arxiv_id") or r.get("alerts")
                or r.get("status") in ("notice","withdrawn","retracted") or r.get("deep")
                or r.get("material",{}).get("license")!="CC BY 4.0" or not r.get("authors")
                or (not daily and r["id"] not in queue)):
            continue
        try:
            k=cache_key(r)
        except ValueError:
            continue
        entry=cache.get(k,{})
        if entry.get("state") in ("paired","hold") or entry.get("day")==day:
            continue
        attempted+=1
        time.sleep(3.2)
        try:
            sections,tables=read(r)
            study=dict(source_key=ai.source_key(r),code=identity(r),checked=ai.now(),
                       fingerprint=ai.sha(ai.encode(sections).decode()),reviews=[],
                       sections={a:len(b) for a,b in sections.items()},tables=tables)
            if entry.get("study",{}).get("fingerprint")==study["fingerprint"]:
                study["reviews"]=entry["study"]["reviews"]
            jobs=[ai.review_job(r,sections,m,True,general=True) for m in FAMILIES[len(study["reviews"]):]]
        except (ValueError,KeyError,OSError,ai.HTTPException) as exc:
            cache[k]=dict(day=day,state=str(exc) if str(exc) in ("tables","incomplete","source","sections","oversize","order","truncated") else "unavailable")
            continue
        totals=ai.balance(entries,day)
        if any(totals[z]+sum(j["upper"] for j in jobs)>ai.LIMITS[z]*8//10 for z in ("day","month","history")):
            print("Review budget queued")
            break
        if ai.now()[:10]!=day or ai.now()[11:16]>="23:50":
            break
        batch=[]
        for j in jobs:
            b=ai.reserve([(r,j)],"deep",day)
            b.update(model=j["model"],reviews=0)
            batch.append(b)
        entries.extend(batch)
        ai.save(path,entries)
        persist("按正文版本预留独立评阅额度")
        for job,b in zip(jobs,batch):
            if any(x["failed"] for x in batch) or ai.now()[:10]!=day or ai.now()[11:16]>="23:56":
                b["open"]=0
                continue
            review(job,study,sections,key,b)
        status="pending"
        if len(study["reviews"])==2:
            try:
                validate(study,r)
                status="paired"
                pairs+=1
            except ValueError:
                status="hold"
                study={}
        cache[k]=dict(day=day,state=status,study=study)
        ai.save(path,entries)
        ai.write_checked(state,cache)
        persist("结算全文评阅并保存章节证据位置")
        print("Reading",attempted,pairs,status)
        if any(x["failed"] for x in batch):
            break
    if cache!=ai.read_checked(state):
        ai.write_checked(state,cache)
        persist("保存待补查正文状态")
    print("ArXiv queue",attempted,"paired",pairs)
