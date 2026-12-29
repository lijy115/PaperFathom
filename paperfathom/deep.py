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
KEY="Q-3"
LEGACY="Q-2"
EPMC="https://www.ebi.ac.uk/europepmc/webservices/rest/"
PMC_ANCHOR=r"[A-Za-z][A-Za-z0-9_.-]{0,99}"


def identity(r):
    code=(r.get("arxiv_id") or "")+(r.get("version") or "")
    if not re.fullmatch(r"\d{4}\.\d{4,5}v[1-9]\d*",code):
        raise ValueError("arxiv version")
    return code


def url(r):
    if not r.get("arxiv_id") and r.get("deep",{}).get("doi")==r.get("doi") and r.get("doi"):
        return "https://pmc.ncbi.nlm.nih.gov/articles/"+r["deep"]["code"].split(".")[0]+"/"
    return "https://arxiv.org/html/"+identity(r)


def cache_key(r,version=KEY):
    binding="" if version==LEGACY else "|".join((*FAMILIES,"seven-v1",r.get("material",{}).get("fingerprint") or ""))
    if not r.get("arxiv_id") and r.get("doi"):
        return "reading-"+ai.sha(version+"PMC|"+r["doi"]+ai.source_key(r)+binding)
    return "reading-"+ai.sha(version+identity(r)+ai.source_key(r)+binding)


def previous(r,cache):
    # Reuse a settled review after a rubric upgrade. The source fingerprint is rechecked on resume.
    current=cache_key(r)
    return current,cache.get(current,cache.get(cache_key(r,LEGACY),{}))


def priority(r,queue,picks):
    return (r["id"] not in picks,-r.get("level",0),not r.get("body_check"),not r.get("venue_code"),
            not bool(set(r.get("domains",[])) & {"B02","B03"} or "A03" in r.get("directions",[])),
            r["id"] not in queue,r["id"])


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
    if r.get("authors"):
        names=norm(clean(body.split('class="ltx_abstract"',1)[0]))
        author=norm(r["authors"][0])
        if len(author)<3 or author not in names:
            raise ValueError("source")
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


def pmc_ids(rows,limit):
    """A directory hint only. Require matching versioned XML and a separate licence before analysis."""
    from urllib.parse import urlencode
    codes=list(dict.fromkeys(r["doi"].lower() for r in rows if r.get("kind")=="paper" and not r.get("arxiv_id")
              and r.get("level",0)>=2 and not r.get("deep") and not r.get("study") and not r.get("alerts")
              and r.get("material",{}).get("license")=="CC BY 4.0" and re.fullmatch(r"10\.\d{4,9}/[\w./-]+",r.get("doi") or "")))
    results={}
    for i in range(0,min(limit,len(codes)),20):
        batch=codes[i:i+20]
        query=urlencode(dict(query=" OR ".join('DOI:"'+d+'"' for d in batch),resultType="core",format="json",pageSize=80))
        try:
            time.sleep(1)
            with urlopen(EPMC+"search?"+query,timeout=15) as f:
                data=json.loads(f.read(6_000_000))
            for item in data["resultList"]["result"]:
                doi=(item.get("doi") or "").lower()
                label=item.get("pmcid") or ""
                if (doi in batch and re.fullmatch(r"PMC[1-9]\d{1,11}",label)
                        and item.get("license")=="cc by" and item.get("isRetracted") not in ("Y",True)):
                    results.setdefault(doi,set()).add(label)
        except (OSError,ValueError,KeyError,TypeError,ai.HTTPException):
            break
    return {k:next(iter(v)) for k,v in results.items() if len(v)==1}


def pmc_copy(r,ref,fetch=None):
    """NLM open data fallback. Require a single published version and independently verify the XML."""
    from xml.etree import ElementTree as ET
    from hashlib import md5
    if not re.fullmatch(r"PMC[1-9]\d{1,11}",ref):
        raise ValueError("source")
    def download(path):
        endpoint="https://pmc-oa-opendata.s3.amazonaws.com/"+path
        time.sleep(1)
        with urlopen(endpoint,timeout=18) as f:
            if f.geturl()!=endpoint:
                raise ValueError("source")
            return f.read(6_000_000)
    fetch=fetch or download
    try:
        listing=ET.fromstring(fetch("?list-type=2&prefix="+ref+".&delimiter=/"))
    except ET.ParseError as exc:
        raise ValueError("source") from exc
    versions=listing.findall("{*}CommonPrefixes/{*}Prefix")
    if len(versions)!=1 or listing.findtext("{*}IsTruncated")!="false":
        raise ValueError("source")
    prefix=versions[0].text or ""
    if not re.fullmatch(ref+r"\.[1-9]\d*/",prefix):
        raise ValueError("source")
    code=prefix.rstrip("/")
    name=prefix+code
    meta=json.loads(fetch(name+".json"))
    if (meta.get("pmcid")!=ref or str(meta.get("version"))!=code.split(".")[1]
            or (meta.get("doi") or "").lower()!=r["doi"].lower()
            or meta.get("is_pmc_openaccess") is not True or meta.get("license_code")!="CC BY"
            or any(meta.get(k) is not False for k in ("is_manuscript","is_historical_ocr","is_retracted"))):
        raise ValueError("source")
    raw=fetch(name+".xml")
    expected="s3://pmc-oa-opendata/"+name+".xml?md5="+md5(raw,usedforsecurity=False).hexdigest()
    if meta.get("xml_url")!=expected:
        raise ValueError("truncated")
    result=parse_pmc(raw,r,ref)
    if result[2]!=code:
        raise ValueError("source")
    return result


def parse_pmc(raw,r,ref):
    from xml.etree import ElementTree as ET
    from .collector import pmc_permission
    if len(raw)>=6_000_000 or b"<!ENTITY" in raw:
        raise ValueError("oversize")
    try:
        if not pmc_permission(raw,r["doi"]):
            raise ValueError("rights")
        doc=ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("truncated") from exc
    meta=doc.find("front/article-meta")
    value=lambda kind:meta.findtext(f"article-id[@pub-id-type='{kind}']","").strip()
    code=value("pmcid-ver")
    norm=lambda s:re.sub(r"[\W_]","",s.casefold())
    title=meta.find("title-group/article-title")
    author=norm(meta.findtext(".//contrib[@contrib-type='author']/name/surname",""))
    if (doc.get("article-type") not in ("research-article","review-article") or value("pmcid")!=ref
            or not re.fullmatch(re.escape(ref)+r"\.[1-9]\d*",code)
            or r.get("pmid") and value("pmid")!=str(r["pmid"])
            or r.get("pmcid") and r["pmcid"]!=ref
            or title is None or norm("".join(title.itertext()))!=norm(r["title"])
            or len(author)<2 or author not in norm(r["authors"][0])
            or any(re.search("retract|correct",x.get("related-article-type",""),re.I) for x in meta.findall("related-article"))):
        raise ValueError("source")
    sections={}
    abstract=meta.find("abstract")
    body=doc.find("body")
    if abstract is None or body is None or len(body.findall("sec"))<3 or any(n.tag!="sec" for n in body):
        raise ValueError("sections")
    floats=doc.findall("floats-group")
    tables=body.findall(".//table-wrap")+doc.findall("floats-group//table-wrap")
    if (not tables or len(tables)!=len(doc.findall(".//table-wrap"))
            or any(x.find(".//td") is None or x.find("caption") is None or not x.get("id") for x in tables)):
        raise ValueError("tables")
    for td in doc.iter():
        if td.tag in ("th","td","tr"):
            td.tail=(" ; " if td.tag=="tr" else " | ")+(td.tail or "")
    for node in [abstract,*body,*[n for group in floats for n in group]]:
        section="abstract1" if node is abstract else node.get("id","")
        if not re.fullmatch(PMC_ANCHOR,section) or section in sections:
            raise ValueError("sections")
        text=" ".join(" ".join(node.itertext()).split())
        text=re.sub(r"(?:https?://|www\.)\S+|[\w.+-]+@[\w.-]+\.\w+","[omitted]",text)
        inspect_text(text)
        sections[section]=text
    headings=" ".join(sec.findtext("title","") for sec in body)
    if (not re.search(r"results|evaluation|experiments",headings,re.I) or not re.search(r"discussion|conclusion",headings,re.I)
            or sum(map(len,sections.values()))<7000):
        raise ValueError("incomplete")
    ai.evidence_blocks(sections)
    return sections,[x.get("id") for x in tables],code


def read(r):
    req=Request(url(r),headers={"User-Agent":"PaperFathom/1 (+https://github.com/lijy115/PaperFathom)"})
    with urlopen(req,timeout=25) as f:
        if f.geturl()!=url(r):
            raise ValueError("redirect")
        return parse(f.read(6_000_000).decode(),r)


def validate(s,r):
    def digest(v):
        return re.fullmatch("[a-f0-9]{64}",v)
    keys=set("source_key checked fingerprint tables sections reviews code".split())
    pmc="doi" in s
    if pmc:
        keys.add("doi")
        if (r.get("arxiv_id") or not s["doi"] or s["doi"]!=r.get("doi") or not re.fullmatch(r"PMC[1-9]\d{1,11}\.[1-9]\d*",s["code"])
                or r.get("pmcid") and r["pmcid"]!=s["code"].split(".")[0]
                or any(not re.fullmatch(PMC_ANCHOR,k) for k in (*s["tables"],*s["sections"]))):
            raise ValueError("source")
    elif (s["code"]!=identity(r) or any(not re.fullmatch(r"S\d+(?:\.[A-Za-z0-9]+)+",t) for t in s["tables"])
            or sorted(s["sections"])!=sorted(["abstract1"]+["S"+str(n) for n in range(1,len(s["sections"]))])):
        raise ValueError("arxiv sections")
    if (set(s)!=keys or "abstract1" not in s["sections"] or s["source_key"]!=ai.source_key(r) or not digest(s["fingerprint"])
            or not datetime.fromisoformat(s["checked"]).tzinfo or not s["tables"] or not 4<=len(s["sections"])<=120
            or not all(type(n)==int and 12<=n<=88000 for n in s["sections"].values())
            or [v["model"] for v in s["reviews"]]!=list(FAMILIES)):
        raise ValueError("manuscript")
    for v in s["reviews"]:
        if (set(v)!=set("model scores reasons anchors sufficient gap at prompt".split()) or v["prompt"] not in (KEY,LEGACY)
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
    if not (r.get("arxiv_id") or r.get("doi")) or r.get("status") in ("notice","withdrawn","retracted") or r.get("alerts"):
        return
    try:
        _,entry=previous(r,cache)
    except ValueError:
        return
    if entry.get("state")=="paired":
        study=entry["study"]
        validate(study,r)
        r.update(deep=study,evidence="E2")


def review(job,study,sections,key,b):
    start=time.monotonic()
    model=b["model"]
    verdict="stop"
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
                result=ai.verify_assessment(reply,model,sections,indexed=True,seven=True,compact=job.get("compact",False))
                result["prompt"]=KEY
                for text in [*result["reasons"].values(),result["gap"]]:
                    inspect_text(text)
                    if "@" in text:
                        raise ValueError("email")
                study["reviews"].append(result)
                b.update(accepted=1,reviews=1)
                verdict="accepted"
            except (TypeError,ValueError,KeyError,AttributeError,IndexError):
                verdict="evidence"
                print("Review held for evidence checks")
        elif status not in (400,401,403,404,422,429):
            raise ValueError("transport")
        else:
            print("Review deferred",status)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ai.HTTPException):
        b["amount"]=b["held"]=job["upper"]
    b.update(elapsed=int(time.monotonic()-start),history=b["amount"],failed=1-b["accepted"])
    return verdict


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
    if not ai.priced(day):
        return
    if daily and any(e["day"]==day and e["task"]=="deep" for e in entries):
        return
    archive=folder/"issues.json"
    issues=json.loads(archive.read_bytes()) if archive.is_file() else []
    picks=set(issues[-1].get("stats",{}).get("picks",[])) if issues else set()
    from .serials import exclusions
    omitted=exclusions(rows,rules["watchlist"])
    rows=[r for r in rows if r["id"] not in omitted]
    rows.sort(key=lambda r:priority(r,queue,picks))
    pmc=pmc_ids(rows,20 if daily else 120)
    blocked=set()
    for r in rows:
        if attempted>=(5 if daily else 45) or pairs>=(1 if daily else 12):
            break
        ref=None if r.get("arxiv_id") else pmc.get((r.get("doi") or "").lower())
        host="pmc" if ref else "arxiv"
        if (host in blocked or r.get("kind")!="paper" or r.get("level",0)<2 or not (ref or r.get("arxiv_id")) or r.get("alerts")
                or r.get("status") in ("notice","withdrawn","retracted") or r.get("deep")
                or r.get("material",{}).get("license")!="CC BY 4.0" or not r.get("authors")
                or r.get("study")):
            continue
        try:
            k,entry=previous(r,cache)
        except ValueError:
            continue
        mirror=bool(ref and not daily and entry.get("state")=="unavailable" and not entry.get("study"))
        # Retry old preflight rejections once. Never retry a paid or held review in this path.
        recheck=bool(ref and not daily and entry.get("state")=="oversize" and not entry.get("study"))
        if entry.get("state") in ("paired","hold") or (entry.get("day")==day and not (mirror or recheck)):
            continue
        attempted+=1
        time.sleep(3.2)
        try:
            if mirror:
                sections,tables,code=pmc_copy(r,ref)
            elif ref:
                endpoint=EPMC+ref+"/fullTextXML"
                with urlopen(endpoint,timeout=30) as f:
                    if f.geturl()!=endpoint:
                        raise ValueError("source")
                    sections,tables,code=parse_pmc(f.read(6_000_000),r,ref)
            else:
                sections,tables=read(r)
                code=identity(r)
            if not all(12<=len(v)<=88000 for v in sections.values()):
                raise ValueError("incomplete")
            study=dict(source_key=ai.source_key(r),code=code,checked=ai.now(),
                       fingerprint=ai.sha(ai.encode(sections).decode()),reviews=[],
                       sections={a:len(b) for a,b in sections.items()},tables=tables)
            if ref:
                study["doi"]=r["doi"]
            if entry.get("study",{}).get("fingerprint")==study["fingerprint"] and entry["study"].get("code")==code:
                study["reviews"]=entry["study"]["reviews"]
            jobs=[ai.review_job(r,sections,m,True,general=True) for m in FAMILIES[len(study["reviews"]):]]
        except (ValueError,KeyError,OSError,ai.HTTPException) as exc:
            status=str(exc) if str(exc) in ("rights","tables","incomplete","source","sections","oversize","order","truncated") else "unavailable"
            if getattr(exc,"code",None) in (403,429):
                cache[k]=dict(entry,day=day,state="throttled" if exc.code==429 else "restricted")
                blocked.add(host)
                continue
            if ref and status=="oversize":
                status="oversize_checked"
            if mirror and status=="unavailable":
                status="mirror_unavailable"
            cache[k]=dict(entry,day=day,state=status)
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
        persist("chore: reserve review capacity by article revision")
        verdict="accepted"
        for job,b in zip(jobs,batch):
            if any(x["failed"] for x in batch) or ai.now()[:10]!=day or ai.now()[11:16]>="23:56":
                b["open"]=0
                continue
            verdict=review(job,study,sections,key,b)
        status="hold" if verdict=="evidence" else "pending"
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
        persist("chore: record review costs and section evidence")
        print("Reading",attempted,pairs,status)
        if verdict=="stop":
            break
    if cache!=ai.read_checked(state):
        ai.write_checked(state,cache)
        persist("chore: record pending full text checks")
    print("Full text queue",attempted,"paired",pairs)
