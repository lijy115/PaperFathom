"""Bounded, title-first ingestion of official open conference directories."""
import html
import json
import re
import time
from contextlib import closing
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen,Request
from http.client import HTTPException

from .catalog import consolidate, connect, identity
from .classifier import ROOT, load_rules, normalized, classify, discovery
from .pipeline import inspect_text


def text(s):
    return " ".join(html.unescape(re.sub("<[^>]+>","",s)).split())


def entries(name,source,body):
    def field(pattern,source):
        m=re.search(pattern,source,re.I|re.S)
        return m[1] if m else ""
    name=source.get("parser",name)
    if name=="neurips":
        for path,title,authors in re.findall(
                r'<a title="paper title" href="(/paper_files/paper/\d{4}/hash/[a-f0-9]+-Abstract-(?:Conference|Datasets_and_Benchmarks_Track)\.html)">(.*?)</a>\s*<span class="paper-authors">(.*?)</span>',body,re.S):
            if path.startswith("/paper_files/paper/"+source["year"]+"/"):
                yield title,text(authors).split(", "),path,None,None
    if name=="pmlr":
        for b in body.split('<div class="paper">')[1:]:
            yield (field(r'<p class="title">(.*?)</p>',b),text(field(r'<span class="authors">(.*?)</span>',b)).split(", "),
                   field(r'href="(https://proceedings\.mlr\.press/[^"]+\.html)"',b),None,None)
    if name=="acl":
        for b in body.split("<strong><a ")[1:]:
            url=field(r"""href=["']?(/20\d\d\.[\w-]+\.[1-9]\d*/)""",b)
            if url:
                authors=re.findall(r'<a [^>]*href=.?/people/[^>]+>(.*?)</a>',b.split("<div")[0],re.I)
                yield field(r'^[^>]+>(.*?)</a>',b),authors,url,None,field(r'abstract-[^>]*><div [^>]*><p>(.*?)</p>',b)
    if name=="ecva":
        for b in body.split('<dt class="ptitle">')[1:]:
            page=field(r"""href=['"]?(papers/eccv_\d{4}/[^"' >]+)""",b)
            if page.startswith("papers/eccv_"+source["year"]+"/"):
                yield (field(r"<a [^>]+>(.*?)</a>",b),text(field(r'<dd>(.*?)</dd>',b)).replace("*","").split(", "),
                       page,field(r"""chapter/(10\.1007/[\w.-]+)""",b),None)
    if name=="ijcai":
        for b in body.split('class="paper-row__text">')[1:]:
            yield (field(r'class="title"[^>]*>(.*?)</a>',b),
                   re.findall(r'<a href="https://ijcai.org/authors/[^"]+">(.*?)</a>',b),
                   field(r'href="(/proceedings/\d{4}/\d+)"',b),None,None)


def download(url):
    req=Request(url,headers={"User-Agent":"PaperFathom/1.2 (+https://github.com/lijy115/PaperFathom)"})
    with urlopen(req,timeout=18) as response:
        if urlsplit(response.url).hostname!=urlsplit(url).hostname:
            raise ValueError("source redirected")
        raw=response.read(16000001)
        if len(raw)>16000000:
            raise ValueError("response size")
        return raw.decode("utf8")


def candidates(name,source,body):
    home=source["url"]
    for title,authors,path,doi,abstract in entries(name,source,body):
        title=text(title)
        if not path or not title or not authors or not authors[0].strip():
            continue
        url=urljoin(home,path)
        if urlsplit(url).hostname!=urlsplit(home).hostname or not re.fullmatch(r"https://[\w./:-]+",url):
            continue
        if not (source.get("_rules") and discovery({"title":title},source["_rules"])) and not re.search(r'vision.language|multimodal|world model|foundation model|medical image|remote sensing|hyperspectral|visual token|self.supervised visual',title,re.I):
            continue
        track=source.get("track")
        if source.get("parser")=="neurips":
            track="dataset" if "Datasets_and_Benchmarks_Track" in path else "main"
        suffix={"main":" Main Conference","dataset":" Dataset Track"}.get(track,"")
        record=dict(kind="paper",source=name,url=url,authors=[text(a) for a in authors if text(a)],
                    title=title,doi=doi,venue=source["venue"]+" "+source["year"]+suffix,
                    published_at=source["year"],first_public_at=source["year"],
                    type="proceedings-article",abstract=text(abstract or "") or None)
        inspect_text(json.dumps(record,ensure_ascii=False))
        yield record


def read_page(item):
    body=download(item["url"])
    title=re.search(r'<title[^>]*>(.*?)</title>',body,re.S|re.I)
    if not title or normalized(item["title"]) not in normalized(text(title[1])):
        return
    m=re.search(r"""(?:id|class)=["']abstract["'][^>]*>(.*?)</(?:div|p)>""",body,re.S|re.I)
    if m and len(text(m[1]))>150:
        item["abstract"]=text(m[1])
        inspect_text(item["abstract"])


def reference_keys(record):
    from .catalog import doi_key
    return sorted({k for x in record.get("reference",[]) if isinstance(x,dict) and isinstance(x.get("DOI"),str)
                   and (k:=doi_key(x["DOI"])) and re.fullmatch(r"10\.\d{4,9}/[\w./:()+-]+",k)})


def link_evidence(study,peer,refs,other):
    """Author strings are search hints. Only deposited DOI references are citation evidence."""
    why=[]
    if peer["doi"].lower() in refs:
        why.append("cites")
    if study["doi"].lower() in other:
        why.append("cited_by")
    for key in ("authors","institutions"):
        names={normalized(x) for x in study.get(key,[]) if x and len(x)>6}
        if any(normalized(x) in names for x in peer.get(key,[]) if x):
            why.append(key)
    return why


def connections(root=ROOT,fetch=download):
    """One rotating batch, driven only by public metadata. No new score or merge from a relationship."""
    from urllib.parse import urlencode
    from .collector import parse_crossref
    from .catalog import doi_key
    from .publisher import link
    rules=load_rules(root)
    now=datetime.now(timezone.utc)
    stamp=now.isoformat(timespec="seconds")
    with closing(connect(root/"data/paperfathom.sqlite3")) as db, db:
        rows=[json.loads(x[0]) for x in db.execute("SELECT payload FROM entries WHERE kind='paper'")]
        known={r["doi"].lower():r for r in rows if r.get("doi")}
        seeds=sorted((r for r in known.values() if "crossref" in r.get("sources",[]) and r.get("level",0)>=3
                      and not r.get("alerts") and r.get("authors") and re.fullmatch(r"10\.\d{4,9}/[\w./:()+-]+",r["doi"])),
                     key=lambda r:(-r["level"],r["id"]))
        if not seeds:
            return
        health={}
        for (payload,) in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for k,v in json.loads(payload).items():
                health.setdefault(k,v)
        old=health.get("crossref_links",{})
        start=old.get("position",0)%len(seeds)
        batch=seeds[start:start+4]
        requests=failed=0
        def query(**params):
            nonlocal requests,failed
            if failed or requests>=4:
                return []
            time.sleep(2)
            requests+=1
            try:
                data=fetch("https://api.crossref.org/works?"+urlencode(params))
                hits=json.loads(data)["message"]["items"]
                if (not isinstance(hits,list) or len(hits)>params["rows"] or
                        any(not isinstance(r,dict) or not isinstance(r.get("DOI"),str) or
                            not isinstance(r.get("reference",[]),list) or not isinstance(r.get("title",[]),list)
                            or not all(isinstance(s,str) for s in r.get("title",[])) for r in hits)):
                    raise ValueError("invalid response")
                return hits
            except (HTTPException,ValueError,TypeError,OSError,KeyError,AttributeError):
                failed+=1
                return []
        def by_doi(keys,fields=""):
            params=dict(filter=",".join("doi:"+k for k in keys),rows=len(keys))
            if fields:
                params["select"]=fields
            return query(**params) if keys else []
        seeds_by_key={r["doi"].lower():r for r in batch}
        references={}
        for result in by_doi(seeds_by_key,"DOI,reference,title"):
            doi=doi_key(result.get("DOI"))
            if doi in seeds_by_key and normalized((result.get("title") or [""])[0])==normalized(seeds_by_key[doi]["title"]):
                references[doi]=reference_keys(result)
        targets=list(dict.fromkeys(k for refs in references.values() for k in [v for v in refs if v not in known][:4]))
        pool=by_doi(targets)
        for key,param in (("authors","query.author"),("institutions","query.affiliation")):
            value=next((s[:110] for r in batch for s in r.get(key,[]) if s and len(s)>6 and "@" not in s),None)
            if value:
                pool.extend(query(**{param:value,"rows":12,"sort":"published","order":"desc"}))
        edges={}
        items={}
        for raw in pool:
            try:
                item=next(parse_crossref(json.dumps({"message":{"items":[raw]}})))
                doi=doi_key(item.get("doi"))
                date=item.get("published_at") or ""
                if (not doi or not item.get("url") or not link(item["url"]) or not item.get("title") or not item.get("authors")
                        or item.get("type") not in ("proceedings-article","journal-article") or item.get("updates")
                        or not re.fullmatch(r"\d{4}(?:-\d\d){0,2}",date) or date>stamp[:10]):
                    continue
                datetime.fromisoformat(date+"-01"*(2-date.count("-")))
                item.update(source="crossref",kind="paper")
                inspect_text(json.dumps(item,ensure_ascii=False))
                for seed in batch:
                    if doi==seed["doi"].lower():
                        continue
                    why=link_evidence(seed,item,references.get(seed["doi"].lower(),[]),reference_keys(raw))
                    if why:
                        edges.setdefault(doi,{})[seed["id"]]=why
                        items[doi]=item
            except (KeyError,TypeError,ValueError,AttributeError,IndexError):
                continue
        selected=[]
        for doi,item in items.items():
            if doi in known or len(selected)>=6:
                continue
            if not ((classify(item,rules) or {}).get("queries") or discovery(item,rules)):
                continue
            selected.append((item,"crossref_links",len(selected)))
        added,_=consolidate(db,selected,stamp,rules)
        known.update({r["doi"]:r for r in added})
        for doi,why in edges.items():
            if doi not in known:
                continue
            peer=known[doi]
            for seed in batch:
                if seed["id"] not in why:
                    continue
                reasons=why[seed["id"]]
                for row,ident,labels in ((seed,peer["id"],reasons),(peer,seed["id"],[{"cites":"cited_by","cited_by":"cites"}.get(x,x) for x in reasons])):
                    row.setdefault("connections",{})[ident]=labels
                    db.execute("UPDATE entries SET payload=? WHERE id=?",(json.dumps(row),row["id"]))
        health["crossref_links"]=dict(checked_at=stamp,requests=requests,returned=len(pool),kept=len(added),added=len(added),
             seeds=len(batch),matched_seeds=len(references),references=sum(len(v) for v in references.values()),
             statuses={"ok":requests-failed,"failed":failed},responses=requests-failed,gaps=0,
             last_parsed=stamp if requests>failed else old.get("last_parsed"),
             changed=0,failures=failed,limited=0,errors={"transport":1} if failed else {},
             position=start if failed else start+len(batch),state="partial" if failed else "normal" if added else "unchanged",
             last_success=old.get("last_success") if failed else stamp,latest_add=stamp if added else old.get("latest_add"))
        print("Reference expansion",requests,len(pool),len(added),failed)
        db.execute("INSERT INTO runs VALUES(?,?,?)",("connections-"+stamp,stamp,json.dumps(health)))


def ingest(root=ROOT,all_sources=False):
    rules=load_rules(root)
    now=datetime.now(timezone.utc)
    stamp=now.isoformat(timespec="seconds")
    dirs=rules["sources"]["directories"]
    keys=list(dirs)
    if not all_sources:
        keys=[keys[now.toordinal()%len(keys)]]
    with closing(connect(root/"data/paperfathom.sqlite3")) as db, db:
        rows=[json.loads(x[0]) for x in db.execute("SELECT payload FROM entries WHERE kind='paper'")]
        identities={k for x in rows for k in identity(x)[0]}
        health={}
        for (raw,) in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for name,state in json.loads(raw).items():
                health.setdefault(name,state)
        for name in keys:
            source=dict(dirs[name],_rules=rules)
            state=health.get(name,{})
            checkpoint=state.get("position",0)
            checked=0
            eligible=[]
            size=None
            failed=False
            try:
                body=download(source["url"])
                size=sum(1 for _ in entries(name,source,body))
                for item in candidates(name,source,body):
                    if (classify(item,rules) or {}).get("queries") or discovery(item,rules):
                        eligible.append(item)
                if not eligible:
                    raise ValueError("empty directory")
                if checkpoint>=len(eligible):
                    checkpoint=0
            except (HTTPException,OSError,UnicodeError,ValueError):
                failed=True
            selected=[]
            for item in eligible[checkpoint:checkpoint+12] if not failed else []:
                checkpoint+=1
                keys_now=set(identity(item)[0])
                if keys_now & identities:
                    continue
                if not item["abstract"] and checked<1:
                    time.sleep(source["delay"])
                    checked+=1
                    try:
                        read_page(item)
                    except (HTTPException,OSError,ValueError):
                        checkpoint-=1
                        break
                identities.update(keys_now)
                selected.append((item,source["venue"],len(selected)))
                if len(selected)==(8 if source.get("parser") else 3):
                    break
            items,conflicts=consolidate(db,selected,stamp,rules)
            health[name]=dict(checked_at=stamp,last_success=state.get("last_success") if failed else stamp,
                directory_entries=size,venue=source["venue"],year=source["year"],directory_complete=False,
                last_parsed=state.get("last_parsed") if failed else stamp,
                latest_add=stamp if items else state.get("latest_add"),
                statuses={"failed" if failed else "ok":1},position=checkpoint,returned=len(eligible),kept=len(items),
                added=len(items),changed=0,limited=0,requests=1+checked,failures=int(failed),errors={},
                state="unavailable" if failed else "normal" if items else "unchanged")
            print("Directory",name,"matches",len(eligible),"retained",len(items),"position",checkpoint)
        db.execute("INSERT INTO runs VALUES(?,?,?)",("directories-"+stamp,stamp,json.dumps(health)))


if __name__=="__main__":
    import sys
    if "--links" in sys.argv:
        connections()
    else:
        ingest(all_sources="--all" in sys.argv)
