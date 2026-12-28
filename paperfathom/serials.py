"""Publication eligibility, separate from academic assessment and work identity."""
import re
from collections import defaultdict
from urllib.parse import urlsplit

from .classifier import normalized


def issn(value):
    digits = re.sub(r"[\s-]", "", str(value)).upper()
    if not re.fullmatch(r"\d{7}[\dX]", digits):
        return None
    if sum((8-i)*(10 if v == "X" else int(v)) for i,v in enumerate(digits)) % 11:
        return None
    return digits[:4]+"-"+digits[4:]


def publisher_status(row, watch):
    """Never treat words in a paper title or a DOI prefix alone as a publisher."""
    registry = watch["excluded_publisher"]
    receipt = row.get("verification") or {}
    publisher = normalized(row.get("publisher") or receipt.get("publisher") or "")
    venue = normalized(row.get("venue") or receipt.get("venue") or "")
    try:
        host = (urlsplit(row.get("url") or "").hostname or "").rstrip(".")
    except ValueError:
        host = ""
    if (re.search(r"\bmdpi\b|multidisciplinary digital publishing institute|molecular diversity preservation international",publisher)
            or host == "mdpi.com" or host.endswith(".mdpi.com") or re.search(r"\bjournal from mdpi\b",venue)):
        return "publisher"
    for key in ("issn","eissn","issn_l"):
        for record in (row,receipt):
            vals = record.get(key) or []
            if any(issn(s) in registry["identifiers"] for s in ([vals] if isinstance(vals,str) else vals)):
                return "issn"
    if venue in registry["titles"] and not (publisher and row.get("doi") and not row["doi"].lower().startswith("10.3390/")):
        return "journal"
    doi = re.sub(r"^https?://(?:dx\.)?doi.org/","",(row.get("doi") or "").lower())
    if doi.startswith("10.20944/preprints") or host in ("www.preprints.org","preprints.org"):
        return "publisher"
    if doi.startswith("10.3390/"):
        return "journal" if venue in registry["ambiguous"] else "pending"
    return None


def exclusions(rows, watch=None):
    if watch is None:
        from .classifier import load_rules
        watch=load_rules()["watchlist"]
    blocked, names, references = {}, defaultdict(list), {}
    for r in rows:
        if r.get("kind","paper")!="paper":
            continue
        uid=r["id"]
        reason=publisher_status(r,watch)
        if reason:
            blocked[uid]=reason
        if r.get("title"):
            names[normalized(r["title"])].append(r)
        if r.get("doi"):
            references[r["doi"].lower()]=uid
        if r.get("arxiv_id"):
            references["10.48550/arxiv."+r["arxiv_id"].lower()]=uid
    for group in names.values():
        for record in group:
            other=references.get((record.get("verification",{}).get("related") or "").lower())
            if other and blocked.get(record["id"]) in ("publisher","issn","journal"):
                blocked.setdefault(other,"related")
        strong=[r for r in group if blocked.get(r["id"]) in ("publisher","issn","journal","related")]
        if not strong:
            continue
        for row in group:
            if row.get("arxiv_id") or row.get("status")=="preprint":
                blocked.setdefault(row["id"],"pending")
    return blocked


def categories(row,watch):
    """Resolve a category only if all relevant matches agree. Preserve mixed ranks."""
    if row.get("venue_kind")!="journal" or row.get("status") not in ("accepted","published"):
        return []
    values=watch["jcr"]["journals"].get(row.get("venue_code"),[])
    choices=[]
    for key in row.get("domains",[])+row.get("directions",[]):
        pattern=watch["category_match"].get(key)
        if pattern:
            choices.extend(x for x in values if re.search(pattern,x[0]))
    return sorted({x[1] for x in choices or values if x[1].startswith("Q")})


def enforce(rows,watch):
    blocked=exclusions(rows,watch)
    for row in rows:
        if row.get("kind")!="paper":
            continue
        row.pop("publisher_rule",None)
        row.pop("quartiles",None)
        why=blocked.get(row["id"])
        if not why:
            ranks=categories(row,watch)
            if ranks:
                row["quartiles"]=ranks
            continue
        row["publisher_rule"]=why
        if row["quality"]["state"]=="NOTICE":
            continue
        pending=why=="pending"
        row.update(level=int(pending),focus=False,reason="出版归属待复核。" if pending else "MDPI 出版限制，保留历史题录。")
        row["quality"].update(state="REVIEW" if pending else "EXCLUDED",level=row["level"],shelves=[])
        if "publisher_"+why not in row["quality"]["codes"]:
            row["quality"]["codes"].append("publisher_"+why)
    return blocked


def directory(watch):
    from .publication import PLATFORMS
    extra={v:k for k,v in watch.get("extra_proceedings",{}).items()}
    extra.update(watch.get("proceedings_series",{}).values())
    data=watch["jcr"]
    return dict(year=data["year"],release=data["release"],source=data["source"],checked=data["checked"],
                platforms=[n for n in PLATFORMS if n!="Preprints.org"], conferences=extra|{x[0]:x[1] for x in watch["conference_identity"]},
                journals={k:[watch["venue_names"][k],*watch["journal_registry"][k],ranks]
                          for k,ranks in data["journals"].items() if any(r[1] in ("Q1","Q2") for r in ranks)})
