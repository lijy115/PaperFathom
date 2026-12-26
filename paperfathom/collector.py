"""Read-only public metadata adapters. No credentials, full text or remote execution."""
import gzip
import io
import zlib
import html
import json
import re
import time
from http.client import HTTPException
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET


def clean(value):
    return " ".join(str(value or "").split()) or None


def plaintext(raw):
    return clean(html.unescape(re.sub(r"<[^>]*>", " ", raw or "")))


def node_text(node):
    return clean("".join(node.itertext())) if node is not None else None


def cross_date(record, key):
    parts = (record.get(key) or {}).get("date-parts", [[]])[0]
    if not parts or not parts[0]:
        return None
    return "-".join(f"{n:02}" for n in parts)


def parse_crossref(data):
    message = json.loads(data)["message"]
    for x in message["items"]:
        yield dict(title=clean((x.get("title") or [None])[0]), doi=x.get("DOI"),
                   url=x.get("URL"), venue=clean((x.get("container-title") or [None])[0]),
                   abstract=plaintext(x.get("abstract")), type=x.get("type"),
                   institutions=sorted({a["name"] for person in x.get("author", [])
                                        for a in person.get("affiliation", []) if a.get("name")}),
                   authors=[clean(a.get("name") or f"{a.get('given','')} {a.get('family','')}")
                            for a in x.get("author", [])],
                   published_at=cross_date(x, "published-online") or cross_date(x, "published"))


def parse_arxiv(data):
    root = ET.fromstring(data)
    if not root.tag.endswith("feed") or root.find("{*}totalResults") is None:
        raise ValueError("arxiv feed")
    for item in root.findall("{*}entry"):
        key = item.findtext("{*}id", "").rsplit("/", 1)[-1]
        if not re.fullmatch(r"\d{4}\.\d{4,5}(?:v\d+)?", key):
            raise ValueError("arxiv response")
        yield dict(title=clean(item.findtext("{*}title")), abstract=clean(item.findtext("{*}summary")),
                   arxiv_id=key, doi=clean(item.findtext("{*}doi")),
                   authors=[clean(a.findtext("{*}name")) for a in item.findall("{*}author")],
                   first_public_at=item.findtext("{*}published"), version_at=item.findtext("{*}updated"),
                   venue="arXiv", url=f"https://arxiv.org/abs/{key}", pdf=f"https://arxiv.org/pdf/{key}")


def parse_pubmed(data):
    root = ET.fromstring(data)
    if root.tag != "PubmedArticleSet":
        raise ValueError("pubmed response")
    for doc in root.findall("PubmedArticle"):
        article = doc.find("MedlineCitation/Article")
        if article is None:
            continue
        pmid = doc.findtext("MedlineCitation/PMID")
        doi = doc.findtext(".//ArticleId[@IdType='doi']")
        authors = []
        for a in article.findall("AuthorList/Author"):
            authors.append(a.findtext("CollectiveName") or
                           clean(f"{a.findtext('ForeName','')} {a.findtext('LastName','')}"))
        published = article.find("ArticleDate[@DateType='Electronic']")
        if published is None:
            published = article.find("Journal/JournalIssue/PubDate")
        parts = []
        if published is not None:
            for key in ("Year", "Month", "Day"):
                token = published.findtext(key, "")
                if key == "Month" and token[:3] in "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split():
                    token = str("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(token[:3])+1)
                if not token.isdigit():
                    break
                parts.append(token.zfill(2))
        yield dict(pmid=pmid, doi=doi, title=node_text(article.find("ArticleTitle")),
                   authors=authors, published_at="-".join(parts) or None,
                   venue=article.findtext("Journal/Title"), url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                   abstract=clean(" ".join(node_text(t) or "" for t in article.findall("Abstract/AbstractText"))))


def parse_hf(data):
    rows = json.loads(data)
    if not isinstance(rows, list):
        raise ValueError("daily papers response")
    for row in rows:
        x = row["paper"]
        key = x["id"]
        yield dict(arxiv_id=key, url=f"https://huggingface.co/papers/{key}",
                   title=clean(x.get("title")), abstract=clean(x.get("summary")),
                   authors=[clean(a.get("name")) for a in x.get("authors", [])],
                   first_public_at=x.get("publishedAt"), venue="arXiv",
                   listed_at=x.get("submittedOnDailyAt") or row.get("publishedAt"),
                   repository=x.get("githubRepo"))


def parse_rss(data):
    root = ET.fromstring(data)
    if root.find("channel") is None:
        raise ValueError("RSS channel")
    for item in root.findall("channel/item"):
        raw = item.findtext("pubDate")
        try:
            stamp = parsedate_to_datetime(raw) if raw else None
            when = stamp.astimezone(timezone.utc).isoformat() if stamp and stamp.tzinfo else None
        except (ValueError, TypeError, OverflowError):
            when = None
        yield dict(title=plaintext(item.findtext("title")), url=clean(item.findtext("link")),
                   abstract=plaintext(item.findtext("description")), published_at=when, kind="news")


def error_code(exc):
    if isinstance(exc, HTTPError):
        return f"HTTP {exc.code}"
    return type(getattr(exc, "reason", exc)).__name__


def decode_body(raw, limit=12_000_000):
    """Some CDNs return gzip despite requesting identity. Bound both byte streams."""
    if len(raw) > limit:
        raise ValueError("response too large")
    if raw.startswith(b"\x1f\x8b"):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as compressed:
                raw = compressed.read(limit + 1)
        except (EOFError, OSError, zlib.error) as exc:
            raise ValueError("invalid gzip") from exc
    if len(raw) > limit or b"<!ENTITY" in raw:
        raise ValueError("response policy")
    return raw


class Client:
    def __init__(self, policy):
        self.policy = policy
        self.next_time = {}
        self.blocked = {}
        self.calls = []

    def get(self, name, params=None, route=""):
        spec = self.policy["sources"][name]
        if name in self.blocked:
            raise self.blocked[name]
        url = urljoin(spec["url"], route)
        if params:
            url += "?" + urlencode(params)
        req = Request(url, headers={"User-Agent": "PaperFathom/0.1 (public metadata research)"})
        for attempt in range(1 + self.policy["retries"]):
            time.sleep(max(0, self.next_time.get(name, 0) - time.monotonic()))
            call = {"url": url, "attempt": attempt+1,
                    "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            self.calls.append(call)
            delay = spec["delay"]
            try:
                with urlopen(req, timeout=self.policy["timeout"]) as response:
                    call["status"] = response.status
                    return decode_body(response.read(12_000_001))
            except (OSError, HTTPError) as exc:
                call["error"] = error_code(exc)
                retry = 2 ** (attempt+1)
                if isinstance(exc, HTTPError):
                    wait = exc.headers.get("Retry-After", "")
                    exc.close()
                    if wait and not wait.isdigit() or wait.isdigit() and int(wait) > 60:
                        self.blocked[name] = exc
                        raise
                    retry = max(retry, int(wait or 0))
                    if exc.code not in (408, 429, 500, 502, 503, 504):
                        if exc.code in (401, 403):
                            self.blocked[name] = exc
                        raise
                delay = max(delay, retry)
                if attempt == self.policy["retries"]:
                    self.blocked[name] = exc
                    raise
            finally:
                self.next_time[name] = time.monotonic() + delay


def paper_page(client, name, query, start, end, n, offset):
    if name == "arxiv":
        # Full-record matches can come solely from a subject category (e.g. cs.CV).
        expr = (f'(ti:"{query}" OR abs:"{query}") AND '
                f'submittedDate:[{start:%Y%m%d}0000 TO {end:%Y%m%d}2359]')
        raw = client.get(name, dict(search_query=expr, sortBy="submittedDate",
                                    sortOrder="descending", start=offset, max_results=n))
        return list(parse_arxiv(raw)), int(ET.fromstring(raw).findtext("{*}totalResults"))
    if name == "crossref":
        raw = client.get(name, {"query.title": query, "filter": f"from-pub-date:{start},until-pub-date:{end}",
                                "rows": n, "offset": offset})
        return list(parse_crossref(raw)), int(json.loads(raw)["message"]["total-results"])
    if name != "pubmed":
        raise ValueError("adapter")
    params = dict(db="pubmed", term=f'"{query}"[Title/Abstract]', mindate=start.strftime("%Y/%m/%d"),
                  maxdate=end.strftime("%Y/%m/%d"), datetype="pdat", retstart=offset,
                  retmax=n, sort="pub date", retmode="json", tool="PaperFathom")
    result = json.loads(client.get(name, params, "esearch.fcgi"))["esearchresult"]
    if not int(result["count"]) and len(query.split()) > 1:
        fields = lambda terms: " AND ".join(f"{term}[Title/Abstract]" for term in terms)
        variants = {"world model": '"world models"[Title/Abstract] OR "world simulator"[Title/Abstract]',
                    "3D medical vision language": '(volumetric OR 3D) AND medical AND (VLM OR "vision language")',
                    "visual token compression": 'visual AND token AND (compression OR pruning OR merging)'}
        for term in dict.fromkeys(filter(None, [variants.get(query), fields(query.split()),
                                                 fields(query.split()[:2]) + " AND " +
                                                 " AND ".join(query.split()[2:]) if len(query.split()) > 2 else None])):
            params["term"] = term
            result = json.loads(client.get(name, params, "esearch.fcgi"))["esearchresult"]
            if int(result["count"]):
                break
    ids = result["idlist"]
    if not ids:
        return [], int(result["count"])
    raw = client.get(name, dict(db="pubmed", id=",".join(ids), retmode="xml", tool="PaperFathom"),
                     "efetch.fcgi")
    rows = list(parse_pubmed(raw))
    if {row["pmid"] for row in rows} != set(ids):
        raise ValueError("incomplete PubMed response")
    return rows, int(result["count"])


def collect(client, name, start, end, query=None, offset=0, resume=False):
    """Return observations and an audit trail even after partial failure."""
    spec = client.policy["sources"][name]
    audit = dict(source=name, query=query, start=str(start), end=str(end), date_field=spec["date"],
                 calls=[], warnings=[], total=None, limited=False, status="ok")
    audit.update(offset=offset, resume=resume)
    rows = []
    def append(batch, page):
        for item in batch:
            item.update(_position=offset+len(rows)+1, _page=page,
                        _at=client.calls[-1]["at"] if client.calls else None)
            rows.append(item)
    previous = len(client.calls)
    page_size = client.policy["page_size"]
    try:
        if spec["kind"] == "news":
            data = list(parse_rss(client.get(name)))
            audit["total"] = len(data)
            for row in data:
                if not row["published_at"]:
                    audit["warnings"].append("unknown publication date")
                elif start <= date.fromisoformat(row["published_at"][:10]) <= end:
                    append([row], 1)
        elif name == "hf":
            for i in range((end-start).days+1):
                day = end - timedelta(days=i)
                for p in range(client.policy["pages"]):
                    batch = list(parse_hf(client.get(name, dict(date=str(day), p=p, limit=50))))
                    append(batch, p+1)
                    if len(batch) < 50:
                        break
                else:
                    audit["limited"] = True
        else:
            for p in range(client.policy["pages"]):
                batch, total = paper_page(client, name, query, start, end, page_size, offset+p*page_size)
                append(batch, offset//page_size+p+1)
                audit["total"] = total
                if offset + len(rows) >= total:
                    break
                if len(batch) < page_size:
                    audit["warnings"].append("short page")
                    break
            audit["limited"] = offset + len(rows) < total
    except (OSError, ValueError, TypeError, IndexError, KeyError, AttributeError,
            HTTPException, ET.ParseError) as exc:
        audit["warnings"].append(error_code(exc))
        audit["status"] = "partial" if rows else "failed"
    audit["calls"] = client.calls[previous:]
    audit["completed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    audit["returned"] = len(rows)
    valid = []
    for x in rows:
        if not x["title"] or not x["url"] or not re.fullmatch(r'https?://[^\s<>]+', x["url"]):
            audit["warnings"].append("missing title or link")
            continue
        x["source"] = name
        valid.append(x)
    if audit["warnings"] and audit["status"] == "ok":
        audit["status"] = "partial"
    return valid, audit
