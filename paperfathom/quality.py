"""Independent scope, evidence and reading decisions. Original source identities stay immutable."""
import hashlib
import html
import json
import re
from collections import Counter
from urllib.parse import urlsplit
from datetime import datetime, timedelta

from .classifier import classify, contains, normalized, discovery


def cleaned(text):
    return " ".join(re.sub(r"</?[A-Za-z][^>]{0,120}>","",html.unescape(text)).split())


def aaai_issue(row):
    """Use the association's published technical-track issue boundaries, never title overlap."""
    key=re.fullmatch(r"10\.1609/aaai\.v(39|40)i([1-9]\d?)\.\d+",str(row.get("doi") or "").lower())
    if not key or row.get("venue")!="Proceedings of the AAAI Conference on Artificial Intelligence":
        return None
    volume,number=key.groups()
    year,technical,separate={"39":("2025",25,26),"40":("2026",43,45)}[volume]
    if ((row.get("volume") and str(row["volume"])!=volume) or (row.get("issue") and str(row["issue"])!=number)
            or not str(row.get("published_at") or row.get("date") or "").startswith(year)):
        return "unverified"
    return "main" if int(number)<=technical else "special" if int(number)<=separate else "mixed"


def anthology_main(row,code):
    """Recognize an organizer's long-paper list or an exact main-proceedings DOI."""
    from .collector import acl_origin
    page=acl_origin(row)
    year=str(row.get("published_at") or row.get("date") or "")[:4]
    if not page or not re.fullmatch(r"202\d",year):
        return False
    venue=row.get("venue")
    if code=="ACL":
        return (venue=="ACL "+year and row.get("url")==page and
                page.startswith("https://aclanthology.org/"+year+".acl-long."))
    return (code=="EMNLP" and page.startswith("https://aclanthology.org/"+year+".emnlp-main.")
            and row.get("doi") and row.get("record_type")=="proceedings-article"
            and row.get("publisher")=="Association for Computational Linguistics"
            and venue=="Proceedings of the "+year+" Conference on Empirical Methods in Natural Language Processing")


# Approved program editions, keyed to the IEEE volume and a revision of the
# organizer's public table (in list order). DOI prefixes alone cannot set a track.
PROGRAMS = {
    "CVPR": ("2025", "Conference on Computer Vision and Pattern Recognition", "52734", 2871,
             "0f4ff37179a7768001acfcf3ef9faf70121234a24b1d7883e41d41d3d6526491"),
    "ICCV": ("2025", "International Conference on Computer Vision", "51701", 2701,
             "a8caa2d58edce9836f06dcf7ad45986a7f7062ffee1c75395238a7e2f4af6b2d"),
    "WACV": ("2026", "Winter Conference on Applications of Computer Vision", "61042", 831,
             "3a6f692884ab633ea03eb3ea777cdb1f2b372bb0613b1534a4201d0475f2d542"),
}


def program_binding(row, code, position):
    """Bind an independently checked table position to one deposited paper."""
    if code not in PROGRAMS or type(position) is not int:
        return ""
    year, venue, volume, length, revision = PROGRAMS[code]
    doi = str(row.get("doi") or "").lower()
    authors = row.get("authors")
    if (not 1 <= position <= length or row.get("kind") != "paper"
            or row.get("publisher") != "IEEE" or row.get("record_type") != "proceedings-article"
            or row.get("venue") != f"{year} IEEE/CVF {venue} ({code})"
            or not re.fullmatch(rf"10\.1109/{code.lower()}{volume}\.{year}\.\d{{5}}", doi)
            or not row.get("title") or not isinstance(authors,list) or not authors
            or not all(isinstance(a,str) and a.strip() for a in authors)):
        return ""
    elements = [revision, position, doi, row["title"], authors]
    raw = json.dumps(elements, ensure_ascii=False, separators=(",", ":")).encode()
    return str(position)+"-"+hashlib.sha256(raw).hexdigest()


def accepted_program(row, code):
    """Discard a stale match after a title, author or identity correction."""
    token = row.get("program_check")
    if not isinstance(token, str) or not re.fullmatch(r"[1-9]\d{0,3}-[a-f0-9]{64}", token):
        return ""
    if token != program_binding(row,code,int(token.split("-")[0])):
        return ""
    return f"https://{code.lower()}.thecvf.com/Conferences/{PROGRAMS[code][0]}/AcceptedPapers"


def identify(row, watch):
    venue = normalized(row.get("venue"))
    from .serials import issn as canonical
    issn = set()
    for key in ("issn","eissn","issn_l"):
        values=row.get(key) or []
        issn.update(filter(None,map(canonical,[values] if isinstance(values,str) else values)))
    legacy = {x for v in watch.get("issn_history",{}).values() for x in v}
    journal = next((k for k,v in watch["issn"].items() if issn.intersection(v)),None)
    if not journal and not issn.intersection(legacy):
        names = {normalized(v):k for k,v in watch["venue_names"].items()}
        names.update({normalized(v):k for v,k in watch["journal_aliases"].items()})
        journal = names.get(venue)
    # ACM Multimedia Systems and Multimedia Retrieval are separate proceedings.
    specific_series=bool(re.search(r"\bmultimedia (?:systems|retrieval)\b",venue))
    record = next((t for t in watch["conference_identity"] if not (t[0]=="ACM MM" and specific_series) and (
                   any(contains(venue,k) for k in [t[1],*(t[5].split(",") if len(t)>5 else [])])
                   or (contains(venue,t[0]) and (venue==normalized(t[0]) or re.search(
                       r"proceedings|conference|findings|workshop|20\d\d|symposium|annual meeting",venue))))),None)
    ambiguous_kdd=record and record[0]=="KDD" and not re.search(r"\b(?:sigkdd|kdd|acm)\b",venue)
    # Full conference names can be the prefix of a different registered series.
    adjacent=record and (
        (record[0]=="ICCV" and re.search(r"\binternational conference on computer vision and\b",venue))
        or (record[0]=="ACM MM" and re.search(r"\bmultimedia in asia\b",venue)))
    proof=row.get("verification") or {}
    edition=re.search(r"\bmiccai (2025|2026)\b",venue)
    camera=bool(record and record[0]=="MICCAI" and proof.get("camera") and proof.get("lncs")
                and proof.get("doi")==row.get("doi") and edition
                and (not proof.get("published") or str(proof["published"]).startswith(edition[1])))
    # Books and unrelated colloquia can share an entire conference title.
    if record and (ambiguous_kdd or adjacent or re.search(r"\b(?:handbook|encyclopedia|textbook)\b",venue)
                   or (row.get("record_type") or proof.get("type")) in {"book","book-chapter","monograph"} and not camera):
        rejected=record[0]
        record = None
        if row.get("venue_code")==rejected:
            for key in ("venue_code","venue_kind","venue_year","track","presentation","proceedings"):
                row.pop(key,None)
    if adjacent and not journal and (row.get("record_type") or proof.get("type"))=="proceedings-article":
        exact=watch.get("extra_proceedings",{}).get(row.get("venue"))
        if exact:
            row.update(venue_code=exact,venue_kind="conference",track="unknown")
    if journal:
        record = None
    if issn.intersection(legacy) and not journal and row.get("venue_code")=="IJAEOG":
        for k in ("venue_code","venue_kind","venue_year"):
            row.pop(k,None)
    if record:
        code,_,_,source,*_ = record
        track = next((k for k in watch["tracks"] if k not in ("main","unknown") and contains(venue,k)),None)
        if not track and code in ("ACL","EMNLP") and anthology_main(row,code):
            track="main"
        if code=="AAAI" and aaai_issue(row)=="main":
            track="main"
        if not track and code in ("EarthVision","WHISPERS"):
            track = "workshop"
        if not track and (contains(venue,"main conference") or (
                code=="CVPR" and re.fullmatch(r"20\d\d ieee cvf conference on computer vision and pattern recognition cvpr",venue)
                and re.fullmatch(r"10\.1109/cvpr\d+\.20\d\d\.\d+",row.get("doi","").lower()))):
            track = "main"
        row.update(venue_code=code,venue_kind="conference",track=track or "unknown",
                   presentation=next((k for k in watch["presentations"] if contains(venue,k)),None),
                   proceedings="https://"+source)
        if track in (None,"main") and row.get("status")=="published" and not row.get("alerts"):
            program=accepted_program(row,code)
            if program:
                row.update(track="main",proceedings=program)
    elif journal and row.get("status")!="preprint" and not row.get("track"):
        row.update(venue_code=journal,venue_kind="journal")
    if row.get("venue_kind"):
        year = re.search(r"\b(?:19|20)\d{2}\b",venue) or re.match(r"(?:19|20)\d{2}",row.get("published_at") or row.get("date",""))
        row["venue_year"] = year[0] if year else None
    if (row.get("venue_code")=="ICLR" and row.get("venue_year") and
            re.fullmatch(r"https://iclr\.cc/virtual/"+row["venue_year"]+r"/poster/[1-9]\d*",row.get("url") or "")):
        row["proceedings"]="https://iclr.cc/virtual/"+row["venue_year"]+"/papers.html"
    verification=row.get("verification",{})
    if camera and row.get("venue_code")=="MICCAI" and row.get("venue_year")==edition[1]:
        page=verification["camera"]
        match=re.fullmatch(r"\d{4}-Paper(\d{4,6})\.html",str(page))
        if (not match or not re.fullmatch(r"\d{5}",str(verification["lncs"])) or not row.get("authors")
                or not row.get("doi") or verification.get("title")!=hashlib.sha256(row["title"].encode()).hexdigest()
                or verification.get("lead")!=normalized(row["authors"][0])):
            raise ValueError("conference identity")
        root="https://papers.miccai.org/miccai-"+edition[1]+"/"
        row.update(track="main",proceedings=root+page,pdf=root+"paper/"+match[1]+"_paper.pdf")


def material_state(r):
    """Rights and level of record evidence are different properties."""
    receipt=r.get("verification",{})
    material=r.get("material",{})
    ai=r.get("ai",{})
    read=ai.get("basis")=="abstract" or bool(r.get("editorial"))
    licensed=bool(material.get("license")=="CC BY 4.0" and material.get("fingerprint"))
    if read:
        return "read"
    if licensed:
        return "licensed"
    if material.get("found") or receipt.get("abstract_source")=="miccai":
        return "rights"
    if receipt.get("abstract_source"):
        return "index"
    if receipt.get("camera"):
        return "restricted"
    return "missing" if r.get("evidence")=="E0" else "record"


DEPTH=("基础题录","中文速览","摘要解读","全文精读","深度评析")


def depth(r,score):
    if r.get("alerts") or r.get("status") in ("notice","withdrawn","retracted"):
        return 0
    if r.get("evidence") in ("E2","E3","E4") and (r.get("deep") or r.get("study") or {}).get("fingerprint"):
        reviewed=(r.get("deep") or r.get("qstudy") or {}).get("reviews",[])
        return 4 if score is not None and len({v["model"] for v in reviewed if v.get("sufficient")})>=2 else 3
    if r.get("ai",{}).get("basis")=="abstract" and r.get("ai",{}).get("abstract_zh"):
        return 2
    return int(bool((r.get("title_zh") or r.get("ai",{}).get("title_zh")) and
                    (r.get("guide") or r.get("brief") or r.get("signals") or r.get("ai",{}).get("one_line"))))


def formal(row):
    return row.get("quality",{}).get("state","INDEXED") in ("INDEXED","RECOMMENDED","FEATURED")


def prior(r):
    return {k:r.get(k) for k in ("level","directions","domains","topics","status","venue_code","track","grade","evidence")}


def official(r, receipt):
    if not receipt or receipt.get("doi")!=r.get("doi") or receipt.get("title")!=hashlib.sha256(r["title"].encode()).hexdigest():
        return
    if (receipt["type"] in ("proceedings-article","journal-article") and receipt.get("published")
            and normalized(receipt.get("venue"))==normalized(r.get("venue")) and r["status"]=="unknown"):
        r.update(status="published",published_at=receipt["published"])
    if receipt.get("abstract_source") and r["evidence"]=="E0":
        r["evidence"]="E1"
    r["verification"] = receipt


def resolve(r, rules, semantic=None):
    """Title as primary evidence. Only validated licensed readings can supply missing context."""
    title = cleaned(r["title"])
    t = normalized(title)
    kw = rules["keywords"]
    a = r.get("ai",{})
    abstract = a.get("abstract_zh") or ""
    data = classify(dict(title=title,abstract=abstract),rules) or {}
    hit = lambda k:any(contains(t,v) for v in kw["scope"][k])
    vertical, peripheral = hit("vertical"),hit("peripheral") or "peripheral" in r.get("cautions",[])
    if re.search(r"\b(cryptocurrency|financial tokens?|market segmentation|customer segmentation|speech segmentation|cognitive psychology|human cognition|future vision|visual acuity|visual impairment|stock market)\b",t) and not re.search(r"\b(imaging|image|fundus|retinal|robotics|navigation|radiology|video)\b",t):
        peripheral=True
    if re.search(r"\b(galaxy clusters?|gravitational lensing|stellar population|astrophysics|redshift)\b",t) and not hit("method"):
        peripheral=True
    if re.search("action conditioned|robotics|visual navigation|latent dynamics",t):
        peripheral=False
    med = bool(re.search(r"\b(ct|pet|mri|polyp|polyps|platelet|renal|glioma|endoscopy|mammography|radiographs?|thyroid nodules?|x ray|ultrasound|retinal|pathology|radiolog\w*|medical|tumou?r|lesion|skin|dental|clinical|patient|surgical|endoscop\w*|anatom\w*|dermoscop\w*|computed tomography)\b|医学|病理",t))
    if re.search(r"\b(soil|root architecture|plant phenotyping|crop roots?|mineral samples?)\b",t) and not re.search(r"\b(patient|clinical|human|medical)\b",t):
        med=False
        vertical=True
    imaging = bool(re.search(r"segment|imag|vision|visual|scan|reconstruc|\b(ct|mri|pet|radiology|radiographs?|ultrasound|vlm|multimodal|surgical vfms?)\b|影像|图像|视觉|多模态",t))
    geo = hit("geo") or any(contains(t,v) for v in kw["terms"]["remote"]+kw["context"]["B03"])
    spectrum = "hyperspectral" in t or "高光谱" in t
    if spectrum and not vertical:
        geo |= bool(re.search("遥感|地表|卫星|地球观测|Indian Pines|Pavia University|Salinas",abstract))
    world = bool(re.search(r"\b(world model\w*|world simulator\w*|latent dynamics|action conditioned prediction|v jepa|dreamerv3)\b|世界模型",t))
    vision = bool(re.search(r"\b(visual|computer vision|vision transformer|vision foundation|vision language|vlm\w*|images?|videos?|mllms?|multimodal (large language|llm)|scene|monocular|gaussian splatting|segmentation|spatial reasoning|jepa)\b|计算机视觉|视觉|图像|视频",t))
    method, task = hit("method"),hit("task")
    transfer = hit("transfer") and (method or task)
    axes = list(dict.fromkeys(data.get("directions",[])+r.get("directions",[])))
    topics = list(data.get("topics",[]))
    if not world:
        axes = [k for k in axes if k!="A03"]
    if world and not peripheral and "A03" not in axes:
        axes.insert(0,"A03")
    if not vision and not (med and imaging or geo or spectrum or world):
        axes = [k for k in axes if k not in ("A01","A02","A04")]
    if "sensor fusion" in t and not vision:
        axes = [k for k in axes if k!="A02"]
    if any(x in t for x in ("token compression","token pruning","token merging")) and vision:
        axes += ["A09"]
    if any(x in t for x in ("video","视频")) and vision:
        axes += ["A07"]
    if (vision or geo or spectrum or med and imaging) and not axes:
        axes.append("A01")
    if peripheral:
        axes = []
    if re.search(r"inspired by|inspired vision|retina inspired",t) and not re.search("diagnos|clinical|patient|screening",t):
        med = False
    if "auxiliary" in r.get("cautions",[]) or re.search("downstream (medical|segmentation)|evaluated on medical",t):
        med = False
    if med and re.search("optical coherence tomography|fundus|acquisition shift|retinal foundation",t):
        imaging = True
    validation=[]
    if "auxiliary" in r.get("cautions",[]) or re.search("downstream medical|evaluated on medical|validated on medical",t):
        validation.append("B02")
        med=False
    if re.search("downstream remote sensing|evaluated on remote sensing|validated on satellite",t):
        validation.append("B03")
        geo=False
    domains = (["B02"] if med and imaging else [])+(["B03"] if geo else [])
    if transfer:
        domains.append("B05")
    if vertical:
        domains=["B04"]
    elif not domains and axes and (world or vision) and not (med or spectrum) and (
            method and (task or re.search("benchmark|representation learning|adaptation|self supervised|survey",t))
            and not re.search(r"using (?:a |the )?(?:cnn|yolo)|system for|platform for",t)):
        domains=["B01"]
    m = semantic or {}
    if m.get("routine")=="yes" and not (transfer and m.get("general")=="yes"):
        vertical = True
        domains=["B04"]
    if m.get("scope")=="outside" and m.get("confidence")=="high" and not vertical:
        peripheral = True
    if not (vertical or peripheral):
        if m.get("scope")=="core" and m.get("axis") not in (None,"none"):
            proposed=m["axis"]
            if proposed!="A03" or world:
                axes.append(proposed)
        if m.get("domain") in ("B02","B03") and abstract and not domains:
            if m["domain"]=="B03" and geo or m["domain"]=="B02" and med and imaging:
                domains=[m["domain"]]
        if m.get("domain")=="B01" and m.get("general")=="yes" and not domains and (world or vision) and (
                m.get("contribution") in ("method","theory","benchmark","analysis") and not med and not spectrum):
            domains=["B01"]
        if m.get("general")=="no" or (m.get("domain") in ("B02","B04") and not transfer):
            domains=[x for x in domains if x!="B01"]
    topics = [k for k in topics if (k not in ("T04","T09","T12") or "A03" in axes)
              and (k not in ("T10","T12") or "B03" in domains)
              and (k not in ("T07","T08","T09") or "B02" in domains)]
    axes=list(dict.fromkeys(axes))
    r.update(display_title=title,directions=axes,domains=domains or ["B00"],topics=topics,
             primary=axes[0] if axes else None)
    return dict(validation=validation,vertical=vertical,peripheral=peripheral,transfer=transfer,method=method,task=task,
                theme=bool(vision or world or geo or spectrum or med and imaging),medical=med)


def scale(weights,values):
    observed = sum(weights[k] for k,x in values.items() if x is not None)
    points = sum(weights[k]*x for k,x in values.items() if x is not None)
    return round(100*points/observed) if observed else None,observed


def evaluate_q(row,reviews,policy):
    """Seven dimensions with independent evidence pointers. Do not convert legacy scores."""
    empty = dict(score=None,grade="U")
    weights=policy["quality"]["Q"]
    if (row.get("evidence") not in ("E2","E3","E4") or not (row.get("study") or row.get("deep") or {}).get("fingerprint")
            or len(reviews)<2 or len({v.get("reviewer") for v in reviews if v.get("reviewer")})!=len(reviews)):
        return empty
    scores=[]
    for v in reviews:
        data=v.get("scores",{})
        if (v.get("fingerprint")!=(row.get("study") or row.get("deep"))["fingerprint"] or not v.get("verified")
                or set(data)!=set(weights) or not all(v.get("evidence",{}).get(k) for k in weights)
                or any(type(x) not in (float,int) or not 0<=x<=5 for x in data.values())):
            return empty
        scores.append(sum(data[k]*w/5 for k,w in weights.items()))
    if max(scores)-min(scores)>=policy["eligibility"]["review_gap"] or any(
            max(v["scores"][k] for v in reviews)-min(v["scores"][k] for v in reviews)>=2 for k in weights):
        return empty
    q=round(sum(scores)/len(scores),2)
    if (q>=90 or any(abs(q-n)<1 for n in (55,70,80,90))) and not all(v.get("confirmed") for v in reviews):
        return empty
    return dict(score=q,grade=next(k for k,v in policy["bands"].items() if q>=v))


def decision(reviews,policy,q):
    if q["score"] is not None:
        return "rated"
    if len(reviews)<2 or len({v["reviewer"] for v in reviews})<2:
        return "pending"
    if any(not v["verified"] for v in reviews):
        return "insufficient"
    weights=policy["quality"]["Q"]
    if any(set(v["scores"])!=set(weights) for v in reviews):
        return "insufficient"
    totals=[sum(v["scores"][k]*w/5 for k,w in weights.items()) for v in reviews]
    if (max(totals)-min(totals)>=policy["eligibility"]["review_gap"] or any(
            max(v["scores"][k] for v in reviews)-min(v["scores"][k] for v in reviews)>=2 for k in weights)):
        return "disagreement"
    avg=round(sum(totals)/len(totals),2)
    return "boundary" if avg>=90 or any(abs(avg-n)<1 for n in (55,70,80,90)) else "pending"


def assess(r,rules,day,previous,semantic=None,second=None):
    policy = rules["scoring"]["quality"]
    flags = resolve(r,rules,semantic)
    model = semantic or {}
    a = r.get("ai",{})
    research = r.get("evidence","E0")!="E0"
    body = research and a.get("basis")=="abstract"
    typed = model.get("contribution") in ("method","benchmark","dataset","analysis","survey","theory","replication")
    method = flags["method"] or typed or body and bool(a.get("method"))
    task = flags["task"] or model.get("task") not in (None,"unknown") or body and bool(a.get("question"))
    core = bool(r["directions"] and (flags["theme"] or model.get("scope")=="core"))
    ordinary = flags["vertical"]
    unrelated = flags["peripheral"]
    dissent=bool(second and (second["scope"]!="core" or second["routine"]=="yes" or second["advice"]=="skip"))
    notice = r.get("status") in ("notice","withdrawn","retracted") or r.get("alerts")
    origin = bool(r.get("sources") and r.get("url") and (r.get("doi") or r.get("arxiv_id") or r.get("pmid")
                  or any(s in rules["sources"].get("directories",{}) and urlsplit(r["url"]).hostname==
                      urlsplit(rules["sources"]["directories"][s]["url"]).hostname for s in r["sources"])))
    conflicted = model.get("scope") in ("ancillary","outside") or model.get("advice")=="skip"
    specific = bool(core and not ordinary and not unrelated and not conflicted)
    contribution = bool(body and a.get("method") and a.get("contribution") and a.get("reason")
                        and not set(r.get("cautions",[])).intersection(("vision","auxiliary","peripheral")))
    experiments = bool(body and a.get("experiments") and a.get("findings"))
    rparts = dict(theme=int(core),objective=1 if specific and method else .6 if core and not unrelated else 0,
                  method=int(bool(method)),task=int(bool(task)),domain=0 if ordinary else .5 if "B00" in r["domains"] else 1,
                  topic=int(bool(r["topics"])))
    relevance,_ = scale(policy["R"],rparts)
    if unrelated or ordinary and not flags["transfer"]:
        relevance=min(relevance,45)
    elif conflicted or not specific:
        relevance=min(relevance,69)
    # A publication or a database backfill cannot rejuvenate an older preprint.
    dates=[s[:10] for s in (r.get("first_public_at"),r.get("date"),r.get("online_at"))
           if s and re.fullmatch(r"\d{4}-\d\d-\d\d",s[:10])]
    try:
        age=(datetime.fromisoformat(day)-datetime.fromisoformat(min(dates))).days
    except ValueError:
        age=-1
    current=0<=age<=30
    # Ignore prose length, model names, generated field count and social attention.
    agreed=bool(second and not dissent and second.get("basis")=="abstract" and second.get("advice")=="track")
    strength=(.58+.16*(model.get("advice")=="track")+.12*(model.get("confidence")=="high")+
              .14*agreed) if typed and model.get("scope")=="core" else None
    resources=bool(r.get("repo_info") and not r["repo_info"].get("archived"))
    pparts=dict(relevance=relevance/100,contribution=strength,
                support=1 if r.get("evidence") in ("E2","E3","E4") else .88 if experiments and agreed
                else .68 if body and experiments else .35 if research else None,
                publication=1 if r.get("status") in ("published","accepted") else .5 if r.get("status")=="preprint" else None,
                materials=.8 if resources else .35 if r.get("repository") else None,
                transfer=.8 if flags["transfer"] else None,recent=max(0,1-age/30) if age>=0 else None)
    coverage=sum(policy["P"][k] for k,v in pparts.items() if v is not None)
    priority=round(sum(policy["P"][k]*(v or 0) for k,v in pparts.items()))
    manuscript=r.get("qstudy") or r.get("deep") or {}
    reviews=[dict(reviewer=x["model"],verified=x["sufficient"],scores=x["scores"],
                  evidence=x["anchors"],fingerprint=manuscript["fingerprint"]) for x in manuscript.get("reviews",[])]
    q = evaluate_q(r,reviews,rules["scoring"])
    grades={r.get("grade"),q["grade"]}
    reasons = []
    level = 0
    if notice:
        reasons.append("notice")
    elif unrelated or ordinary and not flags["transfer"]:
        reasons.append("application" if ordinary else "peripheral")
    elif relevance>=50:
        level=1
        if not research:
            reasons.append("need_abstract")
        if not origin:
            reasons.append("identity")
        if ordinary or conflicted:
            reasons.append("scope_conflict")
        if not task and not method:
            reasons.append("contribution_uncertain")
        if not reasons and relevance>=policy["levels"]["2"][0] and specific:
            level=2
            if dissent:
                reasons.append("second_review")
            if contribution and not dissent and "D" not in grades and model.get("scope")=="core" and typed and model.get("confidence")!="low":
                for tier in (3,4):
                    minimum,cut=policy["levels"][str(tier)]
                    if relevance>=minimum and priority>=cut and (tier!=4 or (
                            second and second["basis"]=="abstract" and second["confidence"]=="high"
                            and second["advice"]=="track" and experiments and "C" not in grades and model["confidence"]=="high"
                            and model["advice"]=="track" and coverage>=80)):
                        level=tier
            if "D" in grades:
                reasons.append("grade_cap")
            reasons.append("abstract_support" if level>=3 else "research_scope")
        elif not reasons:
            reasons.append("review")
    else:
        reasons.append("outside")
    if second and second["advice"]=="review":
        reasons.append("validation_pending")
    if r.get("venue_kind")=="conference" and r.get("track")=="unknown":
        reasons.append("track_unknown")
    state="NOTICE" if notice else ["EXCLUDED","REVIEW","INDEXED","RECOMMENDED","FEATURED"][level]
    labels=["该论文当前未纳入 PaperFathom 重点研究范围。","研究范围、来源或贡献仍需核对。","研究任务与追踪方向相关，具体贡献请核对原文。"]
    reason=("请先核对出版方通知。" if notice else "题名相关，等待补充摘要证据。" if "need_abstract" in reasons
            else "保留为方法研究记录，既有全文评价限制推荐。" if "grade_cap" in reasons
            else a["reason"] if level>=3 else labels[level])
    shelves=[]
    confidence="high" if q["score"] is not None else "medium" if agreed and body else "limited"
    if level>=2 and "D" not in grades and not dissent:
        if q["grade"] in ("S","A","B") and contribution and "C" not in grades:
            shelves.append("academic")
        if current and r.get("status")=="preprint" and relevance>=80 and q["grade"]=="U":
            shelves.append("frontier")
        if r.get("venue_code") and r.get("status")=="published":
            shelves.append("venues")
        if resources and r.get("repository"):
            shelves.append("open")
    if level>=1 and relevance>=75 and origin and (not body or level>=3 and q["grade"]=="U"):
        shelves.append("follow")
    review = dict(version=policy["version"],previous=previous,state=state,level=level,codes=reasons,
                  basis=r["evidence"],C=confidence,shelves=shelves,R=relevance,P=priority,coverage=coverage,Q=q,
                  confidence="title" if not research else "abstract" if body else "metadata",
                  model=model.get("model"),second=(second or {}).get("model"),
                  reviewed_at=(second or {}).get("at") or model.get("at") or day,
                  semantic=model.get("scope","pending" if not notice else "notice"),
                  checks=[key for key in dict.fromkeys(r["directions"]+r["domains"]+r.get("facets",{}).get("类型",[]))
                          if key in rules["scoring"]["checklist"]])
    review["depth"]=depth(r,q["score"])
    review["readable"]=bool(r.get("body_check") or review["depth"]>=3) and not bool(notice)
    review["decision"]=decision(reviews,rules["scoring"],q)
    review["validation"]=flags["validation"]
    review["recall"]=sorted(discovery(r,rules))
    r.update(quality=review,level=level,focus=level>=3,reason=reason)
    return review


def report(rows, health, gaps):
    papers=[r for r in rows if r["kind"]=="paper"]
    active=[r for r in papers if formal(r)]
    per={}
    for k in sorted({k for r in papers for k in r["sources"]}):
        items=[r for r in papers if k in r["sources"]]
        per[k]=[len(items),sum(formal(x) for x in items)]
    q = dict(version=papers[0]["quality"]["version"],total=len(papers),indexed=len(active),
             raw=sum(h.get("returned",0) for h in health.values()),sources=per,
             states=Counter(x["quality"]["state"] for x in papers),axes=Counter(k for x in active for k in x["directions"]),
             evidence=Counter(x["evidence"] for x in papers),published=sum(x.get("status")=="published" for x in papers),
             venues=sum(bool(x.get("venue_kind")) for x in papers),reviewed=sum(bool(x["quality"]["model"]) for x in papers),
             failures=sum(not (h["statuses"].get("ok") or h["statuses"].get("unchanged")) for h in health.values()),gaps=gaps,warnings=[])
    q["partial_failures"]=sorted(k for k,h in health.items() if h["statuses"].get("ok") and h["statuses"].get("failed"))
    q.update(secondary=sum(bool(x["quality"].get("second")) for x in papers),
             evidence_rate=round(1-q["evidence"]["E0"]/len(papers),4),
             publication_rate=round(q["published"]/len(papers),4),
             venue_rate=round(q["venues"]/len(papers),4),
             failed_source_rate=round(q["failures"]/max(len(health),1),4))
    if len(papers)>=100 and (not active or all(x["level"]>=3 for x in active) or
           any(x["level"]>=3 and (x["grade"]=="D" or x["evidence"]=="E0" or x.get("alerts")) for x in papers)):
        raise ValueError("unsafe publication distribution")
    if len(papers)>=100:
        if not q["published"] or q["evidence"]["E0"]>len(papers)*.5:
            q["warnings"].append("metadata")
        q["warnings"] += [k for k,(n,a) in per.items() if n>=20 and a/n<.15]
        q["warnings"] += sorted(k for k,v in health.items() if v.get("returned")==0)
        q["warnings"] += ["partial/"+k for k in q["partial_failures"]]
        q["warnings"] += [k for k in ("A01","A02","A03") if not q["axes"].get(k)]
    return q


def audit_release(rows,issues,meta,folder):
    """Fail closed on broken identities or invalid new recommendations, preserving older issues."""
    from .ai import load_ledger
    q=meta["quality"]
    day=meta["day"]
    by={r["id"]:r for r in rows}
    metrics=folder/"coverage.json"
    if metrics.exists():
        old=json.loads(metrics.read_bytes())["meta"].get("quality",{})
        if old.get("total",0)>=100:
            if q["evidence_rate"]<old.get("evidence_rate",0)-.15:
                q["warnings"].append("abstract_drop")
            for axis,n in q["axes"].items():
                if n>max(50,old.get("axes",{}).get(axis,0)*2):
                    q["warnings"].append("growth/"+axis)
            if old.get("published",0)>50 and q["published"]==0:
                raise ValueError("publication regression")
    if (folder/"usage.json").exists():
        ledger=load_ledger(folder/"usage.json",audit_only=True)
        if any(e["open"] for e in ledger):
            q["warnings"].append("pending_quota")
        batches=[x for x in ledger if x["task"] in ("scope","challenge")]
        q.update(scope_calls=sum(e["calls"] for e in batches),scope_ok=sum(e["accepted"] for e in batches),
                 scope_nano_usd=sum(e["amount"] for e in batches))
    for issue in issues:
        if issue["day"]!=day or not issue.get("policy"):
            continue
        for section,ids in issue["groups"].items():
            for uid in ids:
                r=by[uid]
                if r["kind"]=="paper" and section!="notice" and not formal(r):
                    raise ValueError("bulletin scope")
                if section=="featured" and (r["level"]<4 or not r["quality"].get("second")):
                    raise ValueError("unreviewed headline")
    return q
