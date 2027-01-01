"""Bounded, title-first ingestion of official open conference directories."""
import hashlib
import html
import json
import re
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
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
    if name=="iclr":
        pattern=r'<li><a href="(/virtual/'+source["year"]+r'/poster/[1-9]\d*)">(.*?)</a></li>'
        for link,heading in re.findall(pattern,body,re.S):
            yield heading,[],link,None,None
    if name=="bmvc":
        # Only the numbered rows of the official proceedings are publications.
        # Author affiliations can have nested parentheses and embedded commas.
        for row in re.findall(r'<tr id="paper">(.*?)</tr>',body,re.S):
            number=field(r'<strong>([1-9]\d*)</strong>\s*</span>',row)
            link=re.search(r'<a href="(/proceedings/([1-9]\d*)/)">([^<>]+)</a></strong>\s*'
                           r'<br\s*/?>\s*([^<>]+?)\s*<br\s*/?>',row,re.S)
            if not link or number!=link[2]:
                raise ValueError("invalid proceedings identifier")
            authors=[]
            for label in text(link[4]).split("; "):
                author,sep,affiliation=label.partition(" (")
                if (not author.strip() or not sep or not affiliation.endswith(")")
                        or affiliation.count("(")+1!=affiliation.count(")")):
                    raise ValueError("invalid author affiliation")
                authors.append(author.strip())
            yield link[3],authors,link[1],None,None
    if name=="neurips":
        for path,title,authors in re.findall(
                r'<a title="paper title" href="(/paper_files/paper/\d{4}/hash/[a-f0-9]+-Abstract-(?:Conference|Datasets_and_Benchmarks_Track|Position_Paper_Track)\.html)">(.*?)</a>\s*<span class="paper-authors">(.*?)</span>',body,re.S):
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


def ijcai_sections(body,year):
    """Bind paper links to explicit volume headings. Never infer a track from a number."""
    result={}
    parts=re.split(r'<h2 class="volume-section">(.+?)</h2>',body,flags=re.S)
    for heading,section in zip(parts[1::2],parts[2::2]):
        for path in re.findall(r'href="(/proceedings/'+re.escape(year)+r'/\d+)"',section):
            if path in result and result[path]!=text(heading):
                raise ValueError("ambiguous track")
            result[path]=text(heading)
    return result


def candidates(name,source,body):
    home=source["url"]
    sections=ijcai_sections(body,source["year"]) if source.get("volume_sections") else {}
    for title,authors,path,doi,abstract in entries(name,source,body):
        title=text(title)
        if not path or not title or (source.get("parser")!="iclr" and (not authors or not authors[0].strip())):
            continue
        url=urljoin(home,path)
        if urlsplit(url).hostname!=urlsplit(home).hostname or not re.fullmatch(r"https://[\w./:-]+",url):
            continue
        if not (source.get("_rules") and discovery({"title":title},source["_rules"])) and not re.search(r'vision.language|multimodal|world model|foundation model|medical image|remote sensing|hyperspectral|visual token|self.supervised visual',title,re.I):
            continue
        track=source.get("track")
        if source.get("parser")=="neurips":
            track=("position" if "Position_Paper_Track" in path else
                   "dataset" if "Datasets_and_Benchmarks_Track" in path else "main")
        suffix={"main":" Main Conference","dataset":" Dataset Track","position":" Position Paper Track"}.get(track,"")
        if source.get("volume_sections"):
            section=sections.get(path)
            if not section:
                raise ValueError("missing volume section")
            if section in {"Journal Track","Early Career Spotlight","Sister Conferences Best Papers","Doctoral Consortium"}:
                continue
            suffix=" Main Conference" if section=="Main Track" else " "+section
        record=dict(kind="paper",source=name,url=url,authors=[text(a) for a in authors if text(a)],
                    title=title,doi=doi,venue=source["venue"]+" "+source["year"]+suffix,
                    published_at=source["year"],first_public_at=source["year"],
                    type="proceedings-article",abstract=text(abstract or "") or None)
        inspect_text(json.dumps(record,ensure_ascii=False))
        yield record


def abstract_text(body):
    """Keep all paragraphs under the abstract heading, never the following sections."""
    section=re.search(r"<h2>\s*Abstract\s*</h2>\s*(.*?)</section>",body,re.S|re.I)
    if section:
        block=section[1]
        if re.search(r"<(?:script|style|aside|nav|footer|table|h[1-6])\b",block,re.I):
            return ""
        parts=re.findall(r"<p\b[^>]*>(.*?)</p>",block,re.I|re.S)
        if parts and not re.sub(r"<p\b[^>]*>.*?</p>","",block,flags=re.I|re.S).strip():
            return text(" ".join(parts))
    match=re.search(r"""<(div|p)\b[^>]*(?:id|class)=["'](?:paper-)?abstract["'][^>]*>(.*?)</\1>""",body,re.S|re.I)
    return text(match[2]) if match else ""


def official_index(source):
    if source.get("parser") not in ("bmvc","iclr"):
        return download(source["url"])
    from .bulletin import robot_rules,read_public
    url=source["url"]
    host=urlsplit(url).hostname
    wanted="iclr.cc" if source.get("parser")=="iclr" else f"bmvc{source['year']}.bmva.org"
    if host!=wanted or (wanted=="iclr.cc" and url!=f"https://iclr.cc/virtual/{source['year']}/papers.html"):
        raise ValueError("unexpected proceedings host")
    policy,reason=robot_rules(host,read_public)
    if reason or not policy.can_fetch("PaperFathom",url):
        raise ValueError("directory access policy")
    time.sleep(max(source["delay"],policy.crawl_delay("PaperFathom") or 0))
    body=read_public(url,4000001)
    if not body or len(body)>4000000 or re.search(r"<meta[^>]+(?:noai|noindex|nosnippet)",body,re.I):
        raise ValueError("directory not available")
    return body


def bmvc_abstract(body):
    """Return the exact visible abstract for hashing, excluding the citation block."""
    block=re.search(r'<h2 id="abstract">Abstract</h2>(.*?)<h2(?:\s[^>]*)?>',body,re.S|re.I)
    if not block or re.search(r'<(?:script|style|nav|footer|iframe|table)\b',block[1],re.I):
        return ""
    return text(re.sub(r"<br\s*/?>"," ",block[1],flags=re.I))


def iclr_metadata(item,body):
    """Confirm an organizer program entry without following media or review links."""
    from .collector import contains_contact
    match=re.fullmatch(r"https://iclr\.cc/virtual/(20\d\d)/poster/[1-9]\d*",item["url"])
    if (not match or item['source']!="iclr"+match[1][-2:] or not body or len(body)>600000 or
            re.search(r"<meta[^>]+(?:noindex|noai|nosnippet)",body,re.I)):
        raise ValueError("unverified ICLR presentation")

    def single(tag,cls):
        found=re.findall(r'<'+tag+r'\s+[^>]*class="'+cls+r'"[^>]*>(.*?)</'+tag+'>',body,re.S|re.I)
        return text(found[0]) if len(found)==1 else ""

    heading=single("h1","event-title")
    if (not heading or normalized(heading)!=normalized(item['title']) or
            re.search(r"\b(?:withdrawn|retracted|cancelled)\b",heading,re.I)):
        raise ValueError("presentation title")
    byline=single("div","event-organizers")
    authors=[name.strip() for name in re.split(r"\s*⋅\s*|\s+·\s+",byline)]
    if (contains_contact(byline) or re.search(r"@|https?:",byline,re.I) or len(authors)>220 or
            not all(name and len(name)<=140 and any(c.isalpha() for c in name) for name in authors)):
        raise ValueError("presentation byline")
    inspect_text(json.dumps(authors,ensure_ascii=False))
    item["authors"]=authors
    abstract=single("div","abstract-text-inner")
    if (len(abstract)>=150 and not contains_contact(abstract) and not
            re.search(r"please (?:login|sign in)|login required|abstract (?:not available|withheld)",abstract,re.I)):
        name=item["source"]
        item["directory_proof"]=dict(via=[name],abstract_source=name,
            fingerprint=hashlib.sha256(abstract.encode()).hexdigest(),
            checked=datetime.now(timezone.utc).date().isoformat())


def read_page(item):
    from .bulletin import robot_rules,read_public
    policy,reason=robot_rules(urlsplit(item["url"]).hostname,read_public)
    if reason or not policy.can_fetch("PaperFathom",item["url"]):
        if urlsplit(item["url"]).hostname=="iclr.cc":
            raise ValueError("presentation policy unavailable")
        return
    if urlsplit(item["url"]).hostname=="iclr.cc":
        if not re.fullmatch(r"https://iclr\.cc/virtual/20\d\d/poster/[1-9]\d*",item["url"]):
            raise ValueError("unexpected program address")
        time.sleep(max(8,policy.crawl_delay("PaperFathom") or 0))
        iclr_metadata(item,read_public(item["url"],600001))
        return
    time.sleep(policy.crawl_delay("PaperFathom") or 0)
    bmvc=urlsplit(item["url"]).hostname=="bmvc2025.bmva.org"
    body=read_public(item["url"],500001) if bmvc else download(item["url"])
    if bmvc and len(body)>500000:
        return
    if re.search(r"<meta[^>]+(?:noindex|noai|nosnippet)",body,re.I):
        return
    title=re.search(r'<title[^>]*>(.*?)</title>',body,re.S|re.I)
    if not title or normalized(item["title"]) not in normalized(text(title[1])):
        return
    if bmvc and normalized(item["title"])!=normalized(text(title[1])):
        return
    abstract=bmvc_abstract(body) if bmvc else abstract_text(body)
    if len(abstract)>=150:
        inspect_text(abstract)
        if bmvc or urlsplit(item["url"]).hostname=="ijcai.org":
            name=item["source"]
            item["directory_proof"]=dict(via=[name],abstract_source=name,
                fingerprint=hashlib.sha256(abstract.encode()).hexdigest(),
                checked=datetime.now(timezone.utc).date().isoformat())
        else:
            item["abstract"]=abstract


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


def directory_snapshot(name, source, rules, body):
    """Hash the source order separately from the scoped candidate population."""
    rows=list(entries(name,source,body))
    presentations=source.get("parser")=="iclr"
    if not rows or any(not text(title) or not url or (not presentations and (not authors or not text(authors[0])))
                       for title,authors,url,*_ in rows):
        raise ValueError("incomplete directory metadata")
    parser=source.get("parser",name)
    if presentations:
        year=source["year"]
        if (not re.fullmatch(r"20\d\d",year) or name!="iclr"+year[-2:] or source.get("venue")!="ICLR"
                or source["url"]!=f"https://iclr.cc/virtual/{year}/papers.html"
                or f"<title>ICLR {year} Papers</title>" not in body or "</html>" not in body
                or body.count(f'<li><a href="/virtual/{year}/poster/')!=len(rows)):
            raise ValueError("unverified ICLR program")
    if parser=="bmvc":
        year=source["year"]
        if (urlsplit(source["url"]).hostname!=f"bmvc{year}.bmva.org"
                or f"British Machine Vision Conference {year}: Proceedings</title>" not in body
                or "</table>" not in body or len(re.findall(r"<tr\b",body))!=len(rows)
                or len(re.findall(r'href="/proceedings/\d+/"',body))!=len(rows)):
            raise ValueError("unverified BMVC proceedings")
    if parser=="pmlr":
        base=source["url"].rstrip("/")+"/"
        if any(not row[2].startswith(base) for row in rows) or body.count('<p class="title">')!=len(rows):
            raise ValueError("unverified proceedings volume")
    if parser in ("neurips","ijcai"):
        declared=(re.search(r'data-all="([\d,]+) papers"',body) if parser=="ijcai"
                  else re.search(r'\b([\d,]+) papers\b',body))
        markers=body.count('class="paper-row__text">') if parser=="ijcai" else body.count('title="paper title"')
        if markers!=len(rows) or (declared and int(declared[1].replace(",",""))!=len(rows)):
            raise ValueError("directory count mismatch")
        if parser=="ijcai" and any(not row[2].startswith("/proceedings/"+source["year"]+"/") for row in rows):
            raise ValueError("unexpected directory year")
        if source.get("volume_sections") and set(ijcai_sections(body,source["year"]))!={x[2] for x in rows}:
            raise ValueError("unverified track boundaries")
    if len({x[2] for x in rows})!=len(rows):
        raise ValueError("duplicate directory identifier")
    revision=hashlib.sha256(json.dumps([(u,t) for t,a,u,*_ in rows]).encode()).hexdigest()
    eligible=[item for item in candidates(name,dict(source,_rules=rules),body)
              if (classify(item,rules) or {}).get("queries") or discovery(item,rules)]
    return eligible,len(rows),revision


def directory_owner(db,item):
    """Match an existing exact authority ID, including deposited ACL identifiers."""
    keys=list(identity(item)[0])
    if urlsplit(item["url"]).hostname=="aclanthology.org":
        suffix=urlsplit(item["url"]).path.strip("/")
        if re.fullmatch(r"20\d\d\.[\w-]+\.[1-9]\d*",suffix):
            keys.extend("doi:10.18653/"+prefix+suffix for prefix in ("v1/",""))
    return {row[0] for key in keys for row in db.execute(
        "SELECT id FROM aliases WHERE alias=?",("paper:"+key,))}


def ingest_directory(db,name,source,rules,stamp,old,eligible,total,revision,*,limit=None,
                     evidence=None,metadata_checks=0):
    """Resume by stable identity even when the upstream list has been reordered."""
    if total<len(eligible) or total<=0:
        raise ValueError("invalid directory count")
    evidence=evidence or {}
    identified=set()
    failures=[]
    enriched=0
    unseen=[]
    owners=[]
    for i,item in enumerate(eligible):
        found=directory_owner(db,item)
        if len(found)>1:
            failures.append(i)
        elif found:
            owner=next(iter(found))
            if source.get("parser")=="iclr":
                raw=json.loads(db.execute("SELECT payload FROM entries WHERE id=?",(owner,)).fetchone()[0])
                if not raw.get("authors") or normalized(raw["title"])!=normalized(item["title"]):
                    failures.append(i)
                    continue
            identified.add(owner)
            owners.append(owner)
            proof=evidence.get(item["url"])
            if proof:
                if not re.fullmatch(r"[a-f0-9]{64}",proof["hash"]) or proof["count"]<150:
                    raise ValueError("incomplete abstract receipt")
                raw=json.loads(db.execute("SELECT payload FROM entries WHERE id=?",(owner,)).fetchone()[0])
                if (raw.get("evidence")=="E0" and not raw.get("verification") and
                        normalized(raw["title"])==normalized(item["title"])):
                    # Keep the deposited identity and any analyses. This is an index receipt,
                    # not a licence for storing the abstract or submitting it to a model.
                    raw["verification"]=dict(via=[name],abstract_source=name,
                                             fingerprint=proof["hash"],checked=proof["checked"][:10])
                    raw["evidence"]="E1"
                    if "_restored" in raw:
                        raw["_restored"].update(verification=raw["verification"],evidence="E1")
                    db.execute("UPDATE entries SET payload=? WHERE id=?",(json.dumps(raw),owner))
                    enriched+=1
        else:
            unseen.append(i)
    if old.get("directory_revision")==revision:
        pos=old.get("next_position",0)
        unseen.sort(key=lambda i:(i<pos,i))
    allowance=unseen[:limit]
    attempted=0
    checks=0
    cooldown={}
    selected=[]
    for i in allowance:
        item=dict(eligible[i])
        proof=evidence.get(item["url"])
        if source.get("parser")=="iclr" and not item.get("authors") and (checks>=metadata_checks or cooldown):
            # The title list alone cannot support a publication record.
            break
        attempted+=1
        if proof and not item.get("abstract"):
            if not re.fullmatch(r"[a-f0-9]{64}",proof["hash"]) or proof["count"]<150:
                raise ValueError("incomplete abstract receipt")
            item["directory_proof"]=dict(via=[name],abstract_source=name,
                                         fingerprint=proof["hash"],checked=proof["checked"][:10])
        elif not item.get("abstract") and checks<metadata_checks and not cooldown:
            time.sleep(source["delay"])
            checks+=1
            try:
                read_page(item)
            except (HTTPException,OSError,ValueError) as exc:
                cooldown=directory_failure(exc,old,datetime.now(timezone.utc))
                failures.append(i)
                continue
        if source.get("parser")=="iclr" and not item.get("authors"):
            failures.append(i)
            continue
        selected.append((item,source["venue"],i))
    items,conflicts=consolidate(db,selected,stamp,rules)
    failures.extend(c["audit"] for c in conflicts)
    identified.update(r["id"] for r in items)
    waiting=unseen[attempted:]+failures
    complete=not waiting
    new=sum(r["first_seen_at"]==stamp for r in items)
    matched=len(eligible)-len(waiting)
    admitted=sorted(identified)
    position=waiting[0] if waiting else len(eligible)
    return dict(directory_id=name,source_url=source["url"],directory_revision=revision,
        directory_entries=total,candidate_entries=len(eligible),matched_entries=matched,
        processed_entries=matched+len(failures),excluded_entries=total-len(eligible),
        duplicate_entries=len(owners)+max(0,len(selected)-len(items)-len(conflicts)),
        identified=admitted,failed_entries=len(failures),remaining_entries=len(waiting),
        venue=source["venue"],year=source["year"],directory_complete=complete,
        last_complete_at=stamp if complete else old.get("last_complete_at"),
        last_success_at=stamp,checked_at=stamp,last_success=stamp,last_parsed=stamp,
        latest_add=stamp if new else old.get("latest_add"),
        statuses={"ok":1},position=position,next_position=position,returned=len(eligible),kept=len(items),
        added=new,changed=len(items)-new+enriched,limited=int(not complete),requests=1+checks,
        failures=cooldown.get("failures",0),errors=cooldown.get("errors",{"candidate":len(failures)} if failures else {}),
        next_retry=cooldown.get("next_retry"),host_limited=cooldown.get("host_limited",False),
        state="partial" if not complete else "normal" if items else "unchanged")


def directory_queue(dirs,history,at):
    """Give unfinished volumes a head start without starving stale completed volumes."""
    active=[]
    blocked=set()
    for key,source in dirs.items():
        h=history.get(key,{})
        host=urlsplit(source["url"]).hostname
        if h.get("next_retry") and datetime.fromisoformat(h["next_retry"])>at:
            if h.get("host_limited"):
                blocked.add(host)
            continue
        checked=datetime.fromisoformat(h["checked_at"]) if h.get("checked_at") else datetime(1970,1,1,tzinfo=timezone.utc)
        boost=0 if h.get("directory_complete") or h.get("failures") else 7
        active.append((checked-timedelta(days=boost),key,host))
    return [key for _,key,host in sorted(active) if host not in blocked]


def directory_failure(exc,old,at):
    from .collector import category,retry_seconds
    failure=category(exc)
    header=(getattr(exc,"headers",None) or {}).get("Retry-After","")
    failures=old.get("failures",0)+1
    delay=max(retry_seconds(header),3600*2**min(failures-1,6),86400 if failure=="denied" else 0)
    return dict(failures=failures,errors={failure:1},next_retry=(at+timedelta(seconds=delay)).isoformat(),
                host_limited=failure in ("denied","throttled") or bool(header))


def ingest(root=ROOT,all_sources=False):
    rules=load_rules(root)
    stamp=datetime.now(timezone.utc).isoformat(timespec="seconds")
    dirs=rules["sources"]["directories"]
    with closing(connect(root/"data/paperfathom.sqlite3")) as db, db:
        history={}
        for (raw,) in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for name,state in json.loads(raw).items():
                history.setdefault(name,state)
        keys=directory_queue(dirs,history,datetime.fromisoformat(stamp))
        health={}
        blocked=set()
        for name in keys:
            if not all_sources and len(health)>=rules["sources"].get("directory_batch",2):
                break
            source=dirs[name]
            host=urlsplit(source["url"]).hostname
            if host in blocked:
                continue
            old=history.get(name,{})
            if health:
                time.sleep(source["delay"])
            try:
                eligible,size,revision=directory_snapshot(name,source,rules,official_index(source))
                if size<(old.get("directory_entries") or 0)*.9:
                    raise ValueError("unexpected directory shrinkage")
            except (HTTPException,OSError,UnicodeError,ValueError) as exc:
                health[name]=dict(old,checked_at=stamp,directory_complete=False,
                    statuses={"failed":1},requests=1,added=0,changed=0,kept=0,state="unavailable",
                    **directory_failure(exc,old,datetime.now(timezone.utc)))
                if health[name]["host_limited"]:
                    blocked.add(host)
                continue
            health[name]=ingest_directory(db,name,source,rules,stamp,old,eligible,size,revision,
                limit=rules["sources"].get("directory_candidates",40),metadata_checks=1)
            if health[name]["host_limited"]:
                blocked.add(host)
            print("Directory",name,"matches",len(eligible),"remaining",health[name]["remaining_entries"])
        if health:
            db.execute("INSERT INTO runs VALUES(?,?,?)",("directories-"+stamp,stamp,json.dumps(health)))


if __name__=="__main__":
    import sys
    if "--links" in sys.argv:
        connections()
    else:
        ingest(all_sources="--all" in sys.argv)
