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
from .classifier import ROOT, load_rules, normalized, classify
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
        if not re.search(r'vision.language|multimodal|world model|foundation model|medical image|remote sensing|hyperspectral|visual token|self.supervised visual',title,re.I):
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
        seen={normalized(x["title"]) for x in rows}
        identities={k for x in rows for k in identity(x)[0]}
        health={}
        for (raw,) in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for name,state in json.loads(raw).items():
                health.setdefault(name,state)
        for name in keys:
            source=dirs[name]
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
                    if (classify(item,rules) or {}).get("queries"):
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
                title=normalized(item["title"])
                keys_now=set(identity(item)[0])
                if title in seen or keys_now & identities:
                    continue
                if not item["abstract"] and checked<1:
                    time.sleep(source["delay"])
                    checked+=1
                    try:
                        read_page(item)
                    except (HTTPException,OSError,ValueError):
                        checkpoint-=1
                        break
                seen.add(title)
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
    ingest(all_sources="--all" in sys.argv)
