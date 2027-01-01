"""Reconcile publication evidence without changing work IDs or academic scores."""
import hashlib
import html
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from .classifier import normalized
from .serials import issn

PLATFORMS = ("arXiv","bioRxiv","medRxiv","TechRxiv","Research Square","SSRN","ChemRxiv",
             "ChinaXiv","EarthArXiv","engrXiv","EGUsphere","Preprints.org")
PREFIXES = {"10.2139/ssrn.":"SSRN","10.21203/rs.":"Research Square","10.36227/techrxiv.":"TechRxiv",
            "10.20944/preprints":"Preprints.org","10.31223/":"EarthArXiv","10.31224/":"engrXiv",
            "10.26434/chemrxiv":"ChemRxiv","10.12074/":"ChinaXiv"}
KINDS = ("preprint","conference","journal")


def fingerprint(title):
    return hashlib.sha256(normalized(title).encode()).hexdigest()


def receipt(row, work, checked):
    """Keep only matching bibliographic fields. Never store abstracts or API responses."""
    doi=(row.get("doi") or "").lower()
    if not doi or doi!=(work.get("DOI") or "").lower():
        return None
    title=html.unescape((work.get("title") or [""])[0])
    ratio=SequenceMatcher(None,normalized(row["title"]),normalized(re.sub("<[^>]+>","",title))).ratio()
    if ratio<.95:
        return None
    title_list=work.get("container-title") or []
    venue=next((v for v in title_list if normalized(v)==normalized(row.get("venue"))),None)
    venue=venue or next((v for v in title_list if "MICCAI" in v),None) or (title_list or [""])[0]
    dates=work.get("published-online") or work.get("published") or {}
    parts=(dates.get("date-parts") or [[]])[0]
    date="-".join(f"{int(x):02d}" for x in parts)
    institution=(work.get("institution") or [{}])[0].get("name","")
    obj=dict(title=fingerprint(row["title"]),doi=doi,checked=checked,kind=work.get("type",""),
             venue=html.unescape(venue)[:300],publisher=(work.get("publisher") or "")[:150],
             identifiers=sorted(set(filter(None,map(issn,work.get("ISSN") or [])))),
             date=date,subtype=work.get("subtype") or "",platform=institution if institution in PLATFORMS else "")
    if work.get("ISBN"):
        obj["isbn"]=[k for k in work["ISBN"] if re.fullmatch(r"[0-9X-]{10,17}",k)]
    for rel,field in (("is-preprint-of","published"),("has-preprint","preprint"),("is-version-of","version_of")):
        for entry in (work.get("relation") or {}).get(rel,[]):
            key=re.sub(r"^https?://(?:dx\.)?doi\.org/","",entry.get("id","").lower())
            if re.fullmatch(r"10\.\d{4,9}/[a-z0-9._()/;-]{2,152}",key) and key!=doi:
                obj[field]=key
                break
    return obj


def apply(row, proofs, watch, day):
    if row.get("status") in ("withdrawn","retracted","notice") or row.get("alerts"):
        return
    proof=proofs.get(row["id"],{})
    doi=(row.get("doi") or "").lower()
    if proof and (proof.get("doi")!=doi or proof.get("title")!=fingerprint(row["title"])):
        proof={}
    typ=proof.get("kind") or row.get("record_type") or row.get("verification",{}).get("type")
    if proof:
        row["record_type"]=typ
        if proof["identifiers"]:
            row["issn"]=proof["identifiers"]
        if proof["publisher"]:
            row["publisher"]=proof["publisher"]
        if proof["venue"]:
            row["venue"]=proof["venue"]
        if proof.get("isbn"):
            row["isbn"]=proof["isbn"]
        if proof.get("date") and not row.get("published_at") and typ!="posted-content":
            row["published_at"]=proof["date"]
        row["edition_checked"]=proof["checked"]
    if typ=="posted-content" and proof:
        row["status"]="preprint" if proof["subtype"]=="preprint" else "unknown"
    elif typ in ("journal-article","proceedings-article","book-chapter") and row.get("published_at") and row.get("venue"):
        if row["published_at"][:10]<=day:
            row["status"]="published"
        elif row.get("status")!="accepted":
            row["status"]="unknown"
    if typ=="posted-content" and row.get("status")=="preprint" and not proof and not row.get("platform") and not row.get("arxiv_id"):
        row["status"]="unknown"
    if row.get("arxiv_id"):
        row["platform"]="arXiv"
    elif proof.get("platform"):
        row["platform"]=proof["platform"]
    elif row.get("status")=="preprint" and not row.get("platform"):
        match=next((v for prefix,v in PREFIXES.items() if doi.startswith(prefix)),None)
        if match:
            row["platform"]=match
    if row.get("status")=="preprint":
        for k in ("venue_kind","venue_code","venue_year","track","presentation","proceedings"):
            row.pop(k,None)
    for key in ("published","preprint","version_of"):
        if proof.get(key):
            row["linked_"+key]=proof[key]


def resolve(row,watch):
    """Type the source even if the admission policy will reject it."""
    row.pop("publication",None)
    if row.get("status")=="preprint" and row.get("platform") in PLATFORMS:
        row["publication"]="preprint"
        return
    code=row.get("venue_code")
    typ=row.get("record_type") or row.get("verification",{}).get("type")
    name=row.get("venue","")
    doi=(row.get("doi") or "").lower()
    special=next((val[0] for prefix,val in watch.get("proceedings_series",{}).items()
                  if doi.startswith(prefix) and normalized(name)==normalized(val[1])),None)
    if special or typ=="proceedings-article":
        code=special or watch.get("extra_proceedings",{}).get(name) or code
        if code:
            row.update(venue_code=code,venue_kind="conference",track=row.get("track") or "unknown")
            row.setdefault("venue_year",(row.get("published_at") or "")[:4] or None)
        row["publication"]="conference"
    elif typ in ("book","book-chapter","monograph") and not row.get("verification",{}).get("camera"):
        return
    elif row.get("venue_kind") in ("conference","journal"):
        row["publication"]=row["venue_kind"]
    elif typ=="journal-article" or (row.get("pmid") and row.get("venue") and row.get("status")=="published"):
        row["publication"]="journal"


def manage(rows,watch):
    papers=[r for r in rows if r["kind"]=="paper"]
    by_doi={r["doi"].lower():r for r in papers if r.get("doi")}
    for r in papers:
        if r.get("arxiv_id"):
            by_doi["10.48550/arxiv."+r["arxiv_id"].lower()]=r
        resolve(r,watch)
        r.pop("admission_hold",None)
        r.pop("publication_record",None)
    for r in papers:
        if r.get("linked_published","").startswith(("10.3390/","10.20944/preprints")):
            r["publisher_rule"]="related"
            r.update(level=0,focus=False,reason="出版方关联 MDPI。")
            r["quality"].update(level=0,state="EXCLUDED",shelves=[])
        for k in ("linked_published","linked_preprint","linked_version_of"):
            dest=by_doi.get(r.get(k))
            if not dest or r is dest:
                continue
            if k=="linked_version_of":
                r["version_of"]=dest["id"]
                continue
            early,late=(r,dest) if k=="linked_published" else (dest,r)
            if early.get("status")!="preprint" or late.get("status") not in ("published","accepted"):
                continue
            if (late["level"]>=2 and late.get("venue_code") and (late.get("publication")=="conference"
                    or late.get("publication")=="journal" and {"Q1","Q2"}.intersection(late.get("quartiles",())))):
                early["publication_record"]=late["id"]
                if early.get("first_indexed_at") and (not late.get("first_indexed_at") or early["first_indexed_at"]<late["first_indexed_at"]):
                    late["first_indexed_at"]=early["first_indexed_at"]
            late["preprint_record"]=early["id"]
            if early.get("platform"):
                late["platform"]=early["platform"]
    for r in papers:
        k=r.get("publication")
        reason=None
        if r.get("publication_record"):
            reason="version"
        elif not k:
            reason="identity"
        elif k!="preprint" and (r.get("status") not in ("accepted","published") or not r.get("venue_code")):
            reason="venue"
        elif k=="journal" and not {"Q1","Q2"}.intersection(r.get("quartiles",())):
            reason="quartile"
        if r.get("publisher_rule") or r["quality"]["state"]=="NOTICE":
            continue
        if reason:
            r["admission_hold"]=reason
            if r["level"]>=2:
                r.update(level=1,focus=False,reason={"version":"同一研究已有正式版本。","identity":"待核验出版身份。",
                         "venue":"会刊归属或发表状态待核。","quartile":"未核实相关学科 JIF Q1 或 Q2。"}[reason])
                r["quality"].update(level=1,state="REVIEW",shelves=[])
                r["quality"]["codes"].append("hold_"+reason)
    return check(papers)


def check(rows):
    groups={k:set() for k in KINDS}
    active=set()
    for r in rows:
        if r["kind"]=="paper" and "state" in r["quality"]:
            from .quality import formal
            if formal(r)!=(r["level"]>=2):
                raise ValueError("inconsistent publication level "+r["id"])
        if r["kind"]!="paper" or r["level"]<2:
            continue
        k,uid=r.get("publication"),r["id"]
        if (uid in active or k not in groups or r.get("publisher_rule") or r.get("admission_hold")
                or r.get("publication_record") or (k=="preprint")!=(r.get("status")=="preprint")
                or k=="preprint" and r.get("platform") not in PLATFORMS
                or k!="preprint" and (r.get("venue_kind")!=k or r.get("status") not in ("published","accepted"))
                or k=="journal" and not set(r.get("quartiles",[])) & {"Q1","Q2"}):
            raise ValueError("publication conflict "+uid)
        active.add(uid)
        groups[k].add(uid)
    if active!=set.union(*groups.values()) or len(active)!=sum(map(len,groups.values())):
        raise ValueError("invalid publication partition")
    return {k:len(v) for k,v in groups.items()}


def fetch(url):
    req=urllib.request.Request(url,headers={"User-Agent":"PaperFathom/2.3 (+https://github.com/lijy115/PaperFathom)"})
    # A full preprint page can take longer than a single DOI lookup.
    timeout=55 if url.startswith("https://api.biorxiv.org/details/") else 22
    with urllib.request.urlopen(req,timeout=timeout) as res:
        return json.loads(res.read(9_000_000))


def lookup(rows,proofs,day,limit=24,checks=None):
    """Rotate unresolved works. Every batch is bounded and keyed by DOI and title."""
    from datetime import date
    due=[]
    for r in rows:
        if not r.get("doi") or r.get("publisher_rule") or r.get("status") in ("withdrawn","retracted","notice"):
            continue
        prior=proofs.get(r["id"],{})
        if prior and prior.get("title")==fingerprint(r["title"]) and prior["doi"]==r["doi"]:
            if prior["kind"]!="posted-content" or (date.fromisoformat(day)-date.fromisoformat(prior["checked"])).days<14:
                continue
        if r.get("admission_hold") or not r.get("venue_kind") or r.get("status")=="unknown" or r.get("platform"):
            due.append(r)
    if not due:
        return
    due.sort(key=lambda x:x["id"])
    offset=(date.fromisoformat(day).toordinal()*limit)%len(due)
    queue=(due[offset:]+due[:offset])[:limit]
    from .collector import material_batch, material_failure
    checks=checks if checks is not None else {}
    state=None
    found=0
    for start in range(0,len(queue),8):
        batch=queue[start:start+8]
        args={"filter":",".join("doi:"+x["doi"] for x in batch),"rows":8}
        try:
            state=material_batch(checks,"crossref",len(batch),state)
            records=fetch("https://api.crossref.org/works?"+urllib.parse.urlencode(args))["message"]["items"]
            for item in batch:
                for record in records:
                    proof=receipt(item,record,day)
                    if proof:
                        proofs[item["id"]]=proof
                        state["matched"]+=1
                        found+=1
                        break
        except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
            print("Crossref metadata deferred",type(exc).__name__)
            if material_failure(state,exc):
                break
        time.sleep(3)
    print("Edition checks",len(queue),"matched",found)


def rxiv_entry(server,x):
    doi=x.get("doi","").lower()
    if (not re.fullmatch(r"10\.(?:1101|64898)/[a-z0-9.-]+",doi)
            or x.get("server","").lower()!=server or not x.get("abstract")
            or re.search(r"withdrawn|retracted",x.get("title",""),re.I)):
        return
    stamp=x["date"]
    version="v"+str(int(x["version"]))
    return dict(title=x["title"],authors=[p.strip() for p in x["authors"].split(";") if p.strip()],
                source=server,doi=doi,url="https://www."+server+".org/content/"+doi+version,
                type="posted-content",platform=server[:-4]+"Rxiv",version=version,
                abstract=x["abstract"],first_public_at=stamp if version=="v1" else None,
                version_at=stamp,kind="paper",institutions=[])


def preprint_window(server, old, now, rules, *, pages=16, reader=None, sleep=time.sleep, through_day=None):
    """Close unfinished intervals before advancing to a new overlapping date range."""
    from datetime import date, timedelta
    from .classifier import classify
    from .collector import category, retry_seconds
    from .pipeline import inspect_text
    live_clock=reader is None
    reader=reader or fetch
    stamp=now.isoformat(timespec="seconds")
    boundary=min(through_day or now.date(),now.date())
    anchor=boundary-timedelta(days=2)
    if old.get("through"):
        anchor=min(anchor,date.fromisoformat(old["through"]))
    elif old.get("last_success"):
        anchor=min(anchor,datetime.fromisoformat(old["last_success"]).date()-timedelta(days=1))
    start,end=old.get("window") or [str(anchor),str(boundary)]
    if not start<=end<=str(boundary):
        raise ValueError("invalid preprint interval")
    pos=int(old.get("position",0))
    total=old.get("total") if pos else None
    last_page=old.get("page_hash") if pos else None
    through=old.get("through")
    receipts=list(old.get("receipts",[]))
    items=[]
    count=invalid=attempts=retry=0
    err=None
    for page in range(pages):
        if page:
            sleep(rules["sources"]["preprints"][server]["delay"])
        attempts+=1
        try:
            response=reader(f"https://api.biorxiv.org/details/{server}/{start}/{end}/{pos}/json")
            message=response["messages"][0]
            entries=response["collection"]
            if (message["status"]!="ok" or int(message["cursor"])!=pos or
                    int(message["count"])!=len(entries) or message.get("interval",start+":"+end)!=start+":"+end):
                raise ValueError("pagination mismatch")
            current=int(message["total"])
            if current<pos+len(entries) or not entries and pos<current:
                raise ValueError("incomplete page")
            if total is not None and current!=total:
                # Index changed during a walk. Keep discoveries and recheck the whole interval.
                pos,last_page,total=0,None,None
                err="total_changed"
                break
            total=current
            signature=hashlib.sha256(json.dumps([(x["doi"],x["version"]) for x in entries]).encode()).hexdigest()
            if signature==last_page and entries:
                raise ValueError("repeated preprint page")
            batch=[]
            for n,x in enumerate(entries,1):
                r=rxiv_entry(server,x)
                if r:
                    try:
                        inspect_text(json.dumps(r,ensure_ascii=False))
                    except ValueError:
                        invalid+=1
                        continue
                    if (classify(r,rules) or {}).get("queries"):
                        r.update(_at=stamp,_position=pos+n,_page=page+1)
                        batch.append((r,server,page))
            items.extend(batch)
            count+=len(entries)
            pos+=len(entries)
            last_page=signature
            if pos==total:
                receipts.append(dict(start=start,end=end,count=pos,checked=stamp,terminal=last_page))
                through=max(through or "",end)
                pos,last_page=0,None
                if end>=str(boundary):
                    start=end=None
                    break
                start,end,total=end,str(boundary),None
        except (OSError,TypeError,KeyError,IndexError,ValueError) as exc:
            err=category(exc)
            retry=retry_seconds((getattr(exc,"headers",None) or {}).get("Retry-After",""))
            break
    failures=old.get("failures",0)+1 if err else 0
    if live_clock:
        # Retry-After starts at the failed request, not at the beginning of the batch.
        now=datetime.now(timezone.utc)
        stamp=now.isoformat(timespec="seconds")
    status="partial" if err and count else "failed" if err else "ok"
    state=dict(checked_at=stamp,last_success=old.get("last_success") if err else stamp,
               statuses={status:1},position=pos,window=[start,end] if start else None,
               gaps=int(bool(start)),returned=count,kept=0,added=0,total=total,page_hash=last_page,
               through=through,receipts=receipts[-45:],changed=0,limited=int(bool(start)),
               requests=attempts,failures=failures,errors={err:1} if err else {},quarantined=invalid,
               next_retry=(now+timedelta(seconds=max(retry,min(86400,300*2**min(failures,8))))).isoformat() if err else None,
               state="unavailable" if err and not count else "partial" if start else "normal" if items else "empty")
    return items,state


def collect(root):
    from contextlib import closing
    from datetime import timedelta
    from .ai import read_checked,write_checked
    from .catalog import connect,consolidate
    from .classifier import load_rules,classify
    from .digest import local
    from .publisher import public_row
    folder=root/"data"
    path=folder/"public/editions.json"
    proofs=read_checked(path)
    now=datetime.now(timezone.utc)
    stamp=now.isoformat(timespec="seconds")
    rules=load_rules(root)
    rules["sources"]["sources"].update(rules["sources"]["preprints"])
    with closing(connect(folder/"paperfathom.sqlite3")) as db, db:
        history={}
        for raw, in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for k,v in json.loads(raw).items():
                history.setdefault(k,v)
        states={}
        for server in ("biorxiv","medrxiv"):
            old=history.get(server,{})
            if old.get("next_retry") and now<datetime.fromisoformat(old["next_retry"]):
                continue
            if states:
                time.sleep(rules["sources"]["preprints"][server]["delay"])
            items,state=preprint_window(server,old,now,rules,pages=rules["sources"].get("preprint_pages",16))
            records,conflicts=consolidate(db,items,stamp,rules,"preprints-"+server+"-"+stamp)
            state.update(kept=len(records),added=sum(r["first_seen_at"]==stamp for r in records),
                         changed=sum(r.get("last_substantive_update")==stamp for r in records),conflicts=len(conflicts))
            states[server]=state
            print(server,state["returned"],"screened",len(records),"remaining",state["gaps"],"conflicts",len(conflicts))
        if states:
            db.execute("INSERT INTO runs VALUES(?,?,?)",("preprints-"+stamp,stamp,json.dumps(states)))
        papers=[public_row(json.loads(v),rules) for v, in db.execute("SELECT payload FROM entries WHERE kind='paper'")]
    from .collector import material_checks, material_blocked
    checks=material_checks(folder)
    if not material_blocked(checks,"crossref",history):
        lookup(papers,proofs,local(stamp),checks=checks)
        write_checked(folder/"material-checks.json",checks)
    write_checked(path,proofs)


if __name__=="__main__":
    from .classifier import ROOT
    collect(ROOT)
