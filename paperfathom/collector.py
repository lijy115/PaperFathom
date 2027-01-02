"""Read-only public metadata adapters. No credentials, full text or remote execution."""
import gzip
import hashlib
import random
import threading
import socket
import ssl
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
from urllib.parse import urlencode, urljoin, urlsplit, parse_qsl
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
        updates = [{"type":m["type"],"doi":m["DOI"]} for m in x.get("update-to",[])
                   if isinstance(m,dict) and m.get("type") in ("retraction","correction","withdrawal","expression_of_concern")
                   and isinstance(m.get("DOI"),str)]
        containers=x.get("container-title",[])
        container=next((v for v in containers if re.search("MICCAI|Medical Image Computing|European Conference on Computer Vision",v,re.I)),None)
        yield dict(title=clean((x.get("title") or [None])[0]), doi=x.get("DOI"), updates=updates,
                   publisher=clean(x.get("publisher")), url=x.get("URL"), issn=x.get("ISSN",[]), venue=clean(container or (containers or [None])[0]),
                   abstract=plaintext(x.get("abstract")), type=x.get("type"),
                   institutions=sorted({a["name"] for person in x.get("author", [])
                                        for a in person.get("affiliation", []) if a.get("name")}),
                   authors=[clean(a.get("name") or f"{a.get('given','')} {a.get('family','')}")
                            for a in x.get("author", [])],
                   online_at=cross_date(x,"published-online"), issue_at=cross_date(x,"published-print"),
                   volume=clean(x.get("volume")),issue=clean(x.get("issue")),
                   published_at=cross_date(x,"published-online") or cross_date(x,"published") or cross_date(x,"published-print"))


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


def parse_epmc(items):
    for entry in items:
        source = entry["source"]
        key = entry["id"]
        if not re.fullmatch("[A-Z]+",source) or not re.fullmatch(r"[\w.-]+",key):
            raise ValueError("invalid Europe PMC identity")
        yield dict(pmid=entry.get("pmid"),doi=entry.get("doi"),title=clean(entry.get("title")),
                   venue=clean(entry.get("journalTitle")),issn=[entry.get("journalIssn") or ""],
                   authors=[a.strip() for a in (entry.get("authorString") or "").split(",") if a.strip()],
                   published_at=entry.get("firstPublicationDate"),url=f"https://europepmc.org/article/{source}/{key}",
                   abstract=None,type="posted-content" if "preprint" in entry.get("pubType","").lower() else None)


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
        yield dict(pmid=pmid,doi=doi,pmcid=doc.findtext(".//ArticleId[@IdType='pmc']"),
                   issn=[i.text for i in article.findall("Journal/ISSN") if i.text],
                   volume=article.findtext("Journal/JournalIssue/Volume"),issue=article.findtext("Journal/JournalIssue/Issue"),
                   title=node_text(article.find("ArticleTitle")),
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


def feed_time(raw):
    """Reject naive times. Never infer publication from fetch time or an Atom edit."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        if re.match(r"\s*\d{4}-", raw):
            value = re.sub(r"\s*([TZ])\s*", r"\1", raw.strip())
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            stamp = parsedate_to_datetime(raw)
        if stamp.tzinfo:
            return stamp.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def feed_link(value):
    value = clean(value)
    if not value:
        return None
    try:
        p = urlsplit(value)
        if p.scheme not in ("https", "http") or not p.hostname or p.username or p.password:
            return None
        if p.query and all(k.lower().startswith(("utm_", "mc_")) or k in ("at_campaign", "at_medium") or
                           (k in ("f", "src") and v == "rss") for k, v in
                           parse_qsl(html.unescape(p.query), keep_blank_values=True, max_num_fields=20)):
            value = p._replace(query="").geturl()
        return value
    except ValueError:
        return None


def cited_resources(markup):
    """Extract only links the public feed actually cites, without querying user-supplied URLs."""
    allowed=r"https://(?:arxiv\.org/abs/\d{4}\.\d{4,5}(?:v\d+)?|github\.com/[\w-][\w.-]*/[\w-][\w.-]*|huggingface\.co/(?:(?:datasets|collections|spaces)/)?[\w-][\w.-]*/[\w-][\w.-]*)"
    text = html.unescape((markup or "")[:8192])
    return list(dict.fromkeys(re.findall(r"(?<![\w/=?&])"+allowed+r"""(?=["'\s<>)]|$)""", text)))[:12]


def parse_rss(data):
    """Bound transient evidence. Public archives must never contain these source excerpts."""
    root = ET.fromstring(data)
    atom = root.tag.rsplit("}", 1)[-1] == "feed"
    if atom:
        items = root.findall("{*}entry")
    elif root.find("{*}channel") is not None:
        items = root.findall("{*}channel/{*}item") or root.findall("{*}item")
    else:
        raise ValueError("RSS channel")
    for item in items:
        if atom:
            url = next((a.get("href") for a in item.findall("{*}link")
                        if a.get("rel", "alternate") == "alternate"), None)
            raw = item.findtext("{*}published")
            updated = feed_time(item.findtext("{*}updated"))
            summary = item.findtext("{*}summary") or item.findtext("{*}content")
        else:
            url = item.findtext("{*}link")
            raw = item.findtext("{*}pubDate") or item.findtext("{*}date")
            updated = None
            summary = item.findtext("{*}description")
        # Prefer a syndicated text body over a teaser for publisher feeds. Do
        # not export it. Each editor inspects only the bounded extract below.
        content=item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") if not atom else item.findtext("{*}content")
        if content and len(plaintext(content[:8192]) or "")>len(plaintext((summary or "")[:8192]) or ""):
            summary=content
        stamp = feed_time(raw)
        row = dict(title=plaintext(item.findtext("{*}title")), url=feed_link(url),
                   abstract=(plaintext((summary or "")[:8192]) or "")[:800],
                   published_at=stamp, kind="news")
        cited=cited_resources(summary)
        if cited:
            row["references"]=cited
        if updated and updated != stamp:
            row["source_updated_at"] = updated
        yield row


class PublisherPolicyError(ValueError):
    """Keep an unavailable robots policy distinct from a malformed document."""


US_RELEASES="https://home.treasury.gov/news-data/press-releases/manifest.json"


def us_fiscal(client,name,start,end,audit):
    """Read only the official press-release index and the requested annual slices."""
    from .bulletin import robot_rules,read_public
    spec=client.policy["sources"][name]
    if name!="ustreasury" or spec.get("url")!=US_RELEASES or spec.get("adapter")!="us_fiscal":
        raise ValueError("unknown fiscal publisher")
    policy,blocked=robot_rules("home.treasury.gov",read_public)
    if blocked or not policy.can_fetch("PaperFathom",US_RELEASES):
        raise PublisherPolicyError(blocked or "robots")
    if (policy.crawl_delay("PaperFathom") or 0)>spec["delay"]:
        raise PublisherPolicyError("crawl delay")
    time.sleep(spec["delay"])
    index=json.loads(client.get(name))
    buckets=index.get("searchShards")
    if (index.get("category")!="press-releases" or not isinstance(buckets,list) or not buckets or
            any(not isinstance(v,dict) or type(v.get("startYear"))!=int or
                v.get("endYear")!=v["startYear"] for v in buckets)):
        raise ValueError("fiscal index")
    years={v["startYear"]:v for v in buckets}
    if len(years)!=len(buckets) or not index.get("total") or sum(v["count"] for v in buckets)!=index["total"]:
        raise ValueError("fiscal index count")
    # On January 1 the new annual shard may not exist until the first announcement.
    if (max(years)<end.year-1 or any(y not in years for y in range(start.year,min(end.year,max(years))+1))):
        raise ValueError("missing fiscal year")
    seen=set()
    records=[]
    for year in range(min(end.year,max(years)),min(start.year,max(years))-1,-1):
        part=years[year]
        path=f"/news-data/press-releases/search/{year}.json"
        if part.get("path")!=path or type(part.get("count"))!=int or part["count"]<=0:
            raise ValueError("fiscal shard")
        if not policy.can_fetch("PaperFathom",urljoin(US_RELEASES,path)):
            raise PublisherPolicyError("robots")
        annual=json.loads(client.get(name,route=path))
        rows=annual.get("items")
        if (annual.get("category")!="press-releases" or not isinstance(rows,list)
                or annual.get("range")!={"startYear":year,"endYear":year}
                or annual.get("count")!=part["count"] or len(rows)!=part["count"]):
            raise ValueError("incomplete fiscal shard")
        for entry in rows:
            link=entry["url"]
            stamp=entry["datetime"]
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",stamp):
                raise ValueError("fiscal date")
            when=datetime.strptime(stamp,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            # Annual files also contain readouts, testimony and older category pages.
            if entry.get("sectionSlug") in ("readouts","statements-remarks","testimonies","."):
                continue
            if entry.get("sectionSlug")!="press-releases":
                raise ValueError("fiscal section")
            local=date.fromisoformat(entry["date"])
            if local.year!=year or (when.date()-local).days not in (0,1):
                raise ValueError("inconsistent fiscal date")
            if not re.fullmatch(r"/news/press-releases/[a-z]{1,6}\d{1,8}/?",link) or link.rstrip("/") in seen:
                raise ValueError("duplicate or invalid fiscal release")
            seen.add(link.rstrip("/"))
            title=plaintext(entry["title"])
            if not title or len(title)>700:
                raise ValueError("fiscal title")
            records.append(dict(kind="news",title=title,url=urljoin(US_RELEASES,link),
                                published_at=when.isoformat(),abstract=""))
    audit["channel_size"]=len(records)
    return records


def euro_indicators(client, name):
    """Use the publisher's dated release code for a query-free permanent address."""
    from .bulletin import robot_rules,read_public
    from .classifier import indicator_feed
    source=client.policy["sources"][name]
    if name!="eurostat" or source["url"]!=indicator_feed():
        raise ValueError("indicator feed")
    policy,error=robot_rules("ec.europa.eu",read_public)
    if error or not policy.can_fetch("PaperFathom",source["url"]):
        raise PublisherPolicyError(error or "robots")
    items=list(parse_rss(client.get(name)))
    seen=set()
    for item in items:
        link=re.fullmatch(r"https://ec\.europa\.eu/eurostat/product\?code=([1-9]-(\d{8})-[a-z]{2})",item.get("url") or "")
        if (not link or link[1] in seen or not item.get("published_at") or not item.get("title") or
                datetime.strptime(link[2],"%d%m%Y").date().isoformat()!=item["published_at"][:10]):
            raise ValueError("invalid or duplicate Euro indicator")
        item["url"]="https://ec.europa.eu/eurostat/en/web/products-euro-indicators/w/"+link[1]
        if not policy.can_fetch("PaperFathom",item["url"]):
            raise PublisherPolicyError("robots")
        seen.add(link[1])
    return items


def treasury_releases(client, name, payload, start, audit, *, targets=None):
    """GOV.UK syndicates edit times. Verify each original announcement before admission."""
    from .bulletin import robot_rules, read_public, clean
    from .markets import admit
    cache=client.policy["sources"][name].get("release_times",{})
    items=list(parse_rss(payload))
    audit["channel_size"]=len(items)
    allowed=None
    for item in items:
        link=item.get("url") or ""
        if targets is not None and link not in targets:
            continue
        updated=item.get("source_updated_at") or item.get("published_at")
        if (not re.fullmatch(r"https://www\.gov\.uk/government/news/[a-z0-9-]+",link)
                or not admit(item.get("title") or "",name) or updated and updated[:10]<str(start)):
            continue
        path=urlsplit(link).path
        api="https://www.gov.uk/api/content"+path
        published=cache.get(link)
        if targets is not None or not published or updated!=published:
            if allowed is None:
                allowed,reason=robot_rules("www.gov.uk",read_public)
                if reason:
                    raise PublisherPolicyError(reason)
            if not allowed.can_fetch("PaperFathom",api):
                audit["warnings"].append("publisher rules")
                continue
            record=json.loads(client.get(name,route=api))
            published=feed_time(record.get("first_published_at"))
            sources=record.get("links",{}).get("organisations",[])
            if (not published or record.get("base_path")!=path or record.get("locale")!="en"
                    or record.get("schema_name")!="news_article" or record.get("withdrawn_notice")
                    or plaintext(record.get("title"))!=item["title"]
                    or not any(x.get("base_path")=="/government/organisations/hm-treasury" for x in sources)
                    or updated and published>updated
                    or re.search(r"©|all rights reserved|third.party copyright",
                                 record.get("details",{}).get("body") or "",re.I)):
                audit["warnings"].append("unverified announcement")
                continue
            # Keep a short, attributable statement in memory only. A feed
            # teaser is sometimes just a repetition of the announcement title.
            body=record.get("details",{}).get("body") or ""
            parts=re.findall(r"<p\b[^>]*>(.*?)</p>",body,re.I|re.S)
            evidence=clean(" ".join(plaintext(p) or "" for p in parts[:3]),item["title"])
            if len(evidence)>len(item.get("abstract") or ""):
                item["abstract"]=evidence
        item["published_at"]=published
        if updated==published:
            item.pop("source_updated_at",None)
        yield item


def national_statistics(client, name, payload, start, end, audit):
    """The NBS feed has a zone-less 12-hour clock. Require the signed release's local time."""
    from .digest import CN
    from .bulletin import robot_rules, read_public
    channel=ET.fromstring(payload).find("channel")
    if channel is None:
        raise ValueError("statistics channel")
    cache=client.policy["sources"][name].get("release_times",{})
    raw=channel.findall("item")
    audit["channel_size"]=len(raw)
    allowed=None
    for item,entry in zip(raw,parse_rss(payload)):
        url=entry.get("url") or ""
        m=re.fullmatch(r"https://www\.stats\.gov\.cn/sj/zxfb/(\d{6})/t(\d{8})_\d+\.html",url)
        if not m or not m[2].startswith(m[1]) or (item.findtext("source") or "").strip() not in ("","国家统计局"):
            continue
        day=datetime.strptime(m[2],"%Y%m%d").date()
        if not start-timedelta(days=1)<=day<=end+timedelta(days=1):
            continue
        timestamp=cache.get(url)
        if not timestamp:
            if allowed is None:
                allowed,reason=robot_rules("www.stats.gov.cn",read_public)
                if reason:
                    raise PublisherPolicyError(reason)
            if not allowed.can_fetch("PaperFathom",url):
                audit["warnings"].append("publisher rules")
                continue
            notice=client.get(name,route=url).decode("utf8")
            meta=re.search(r'<meta\s+name="PubDate"\s+content="(\d{4}/\d{2}/\d{2} \d{2}:\d{2})"',notice,re.I)
            source=re.search(r'<meta\s+name="ContentSource"\s+content="([^"]*)"',notice,re.I)
            headline=re.search(r'<meta\s+name="ArticleTitle"\s+content="([^"]+)"',notice,re.I)
            title=entry.get("title") or ""
            # Some original NBS statistical releases have an empty byline. Require
            # the exact official title, release path and a primary statistical series.
            primary=bool(headline and plaintext(headline[1])==title and
                re.search(r"^(?:国家统计局关于|[0-9年月—－-]+(?:月份|中旬|下旬|上旬)|\d{4}年\d+月)",title)
                and not re.search("解读|专访|转载|记者|评论|读懂|报道",title))
            signed=source and (source[1]=="国家统计局" or not source[1] and primary)
            if not signed or re.search(r'不得转载|未经许可不得|<meta[^>]+(?:noindex|noai|nosnippet)',notice,re.I):
                audit["excluded_rights"]=audit.get("excluded_rights",0)+1
                continue
            if not meta:
                audit["warnings"].append("unverified announcement")
                continue
            local=datetime.strptime(meta[1],"%Y/%m/%d %H:%M").replace(tzinfo=CN)
            timestamp=local.astimezone(timezone.utc).isoformat()
        entry["published_at"]=timestamp
        yield entry


def fiscal_releases(client,name,payload,start,end,audit):
    """Cross-check Hong Kong open data against the release's actual local clock."""
    from .digest import CN
    from .bulletin import robot_rules,read_public
    page=json.loads(payload)
    records=page["results"]
    audit["channel_size"]=len(records)
    if len(records)!=page["total-count"] or len(records)!=page["returned-count"]:
        raise ValueError("incomplete fiscal release list")
    policy,reason=robot_rules("www.info.gov.hk",read_public)
    if reason:
        raise PublisherPolicyError(reason)
    cache=client.policy["sources"][name].get("release_times",{})
    for rec in records:
        link=rec["link"]
        day=datetime.strptime(rec["date"],"%d.%m.%Y").date()
        if not start<=day<=end:
            raise ValueError("release date outside requested range")
        if name=="hktreasury":
            from .markets import admit
            if not admit(rec["title"],name):
                continue
        if not re.fullmatch(r"https://www\.info\.gov\.hk/gia/general/\d{6}/\d{2}/P\d+\.htm",link):
            continue
        if day.strftime("/%Y%m/%d/") not in link or not policy.can_fetch("PaperFathom",link):
            audit["warnings"].append("unverified announcement")
            continue
        published=cache.get(link)
        if not published:
            raw=client.get(name,route=link).decode("utf8")
            match=re.search(r"香港時間(\d{1,2})時(\d{1,2})分",raw)
            if not match or re.search(r"<meta[^>]+(?:noindex|noai|nosnippet)",raw,re.I):
                audit["warnings"].append("unverified announcement")
                continue
            clock=datetime(day.year,day.month,day.day,int(match[1]),int(match[2]),tzinfo=CN)
            published=clock.astimezone(timezone.utc).isoformat()
        yield dict(kind="news",title=re.sub(r"\s*\(\d{1,2}\.\d{1,2}\.\d{4}\)$","",rec["title"]),
                   abstract=(plaintext(rec.get("description")) or "")[:800],published_at=published,url=link)


def parse_releases(data, url):
    """GitHub's Atom feed reports update time only. Require a public release timestamp."""
    releases = json.loads(data)
    if not isinstance(releases, list):
        raise ValueError("release list")
    project = urlsplit(url).path.split("/")[2:4]
    prefix = "https://github.com/" + "/".join(project) + "/releases/tag/"
    for item in releases:
        link = feed_link(item.get("html_url"))
        if item.get("draft") or item.get("prerelease") or not link or not link.lower().startswith(prefix.lower()):
            continue
        body = (item.get("body") or "")[:8192]
        row = dict(title=clean(item.get("name") or item.get("tag_name")), url=link,
                   abstract=(plaintext(body) or "")[:800],
                   published_at=feed_time(item.get("published_at")), kind="news")
        cited = cited_resources(body)
        if cited:
            row["references"] = cited
        yield row


def feed_validators(headers):
    """Only cache a short, syntactically valid HTTP validator. Never store cookies."""
    values = {}
    tag = headers.get("ETag", "")
    if (isinstance(tag, str) and re.fullmatch(r'(?:W/)?"[a-zA-Z0-9._=:-]{1,96}"', tag)
            and not re.search(r"sk-|gh[pousr]_|github_pat_", tag, re.I)):
        values["ETag"] = tag
    modified = headers.get("Last-Modified", "")
    if (isinstance(modified, str) and re.fullmatch(r"[A-Za-z]{3}, \d{2} [A-Za-z]{3} \d{4} "
                                                   r"\d{2}:\d{2}:\d{2} GMT", modified)
            and feed_time(modified)):
        values["Last-Modified"] = modified
    return values


def release_quota(spec, status, headers):
    """Share only explicit rate-limit evidence from the GitHub release API."""
    if not spec.get("release") or urlsplit(spec["url"]).netloc != "api.github.com":
        return 0
    fields = {k.lower(): str(v).strip() for k, v in (headers or {}).items()
              if k.lower() in ("retry-after", "x-ratelimit-remaining", "x-ratelimit-reset")}
    now = int(time.time())
    exhausted = fields.get("x-ratelimit-remaining") == "0"
    delay = retry_seconds(fields.get("retry-after", "")) if status in (403, 429) else 0
    if exhausted:
        expiry = fields.get("x-ratelimit-reset", "")
        reset = int(expiry) if re.fullmatch(r"[0-9]{1,10}", expiry) else 0
        delay = max(delay, reset - now if now < reset <= now + 86400 else 3600)
    if status == 429 or delay:
        return now + max(60, delay) + 1
    return 0


def release_batches(config, fetch):
    """Respect per-host pacing across the otherwise independent feed clients."""
    ready = 0
    for job in config:
        name, policy = job[:2]
        spec = policy["sources"][name]
        if not spec.get("release"):
            continue
        wait = ready - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        scans = list(fetch(job))
        yield from scans
        calls = [c for _, _, scan in scans for c in scan.get("calls", [])]
        if any(c.get("release_pause") for c in calls):
            break
        if calls:
            ready = time.monotonic() + spec["delay"]


def prepare_feeds(policy, db, now, light=False):
    """Restore per-endpoint validators from the last accepted snapshot and respect backoff."""
    sources = policy["sources"]
    wanted = {name for name, spec in sources.items() if spec["kind"] == "news"}
    history = {}
    paused=set()
    if wanted and db is not None:
        from .bulletin import publisher_pauses
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='entries'").fetchone():
            payloads=db.execute("SELECT payload FROM entries WHERE kind='news' AND instr(payload,'origin_retry')")
            paused=publisher_pauses((json.loads(value) for value, in payloads),now,feeds=True)
        for payload, in db.execute("SELECT health FROM runs ORDER BY stamp DESC,rowid DESC"):
            for name, state in json.loads(payload).items():
                if name in wanted:
                    history.setdefault(name, state)
            if history.keys() >= wanted:
                break
    release_blocked = any(sources[n].get("release") and state.get("feed_url") == sources[n]["url"]
                          and state.get("release_pause", 0) > now.timestamp() for n, state in history.items())
    for name in wanted:
        spec = sources[name]
        old = history.get(name, {})
        if old.get("feed_url", spec["url"]) != spec["url"]:
            old = {}
        retry = old.get("next_retry")
        if (urlsplit(spec["url"]).hostname in paused or not spec.get("enabled", True)
                or (release_blocked and spec.get("release"))
                or (light and spec.get("priority", 2) != 1)
                or (retry and datetime.fromisoformat(retry) > now)):
            del sources[name]
            continue
        spec = sources[name] = dict(spec)
        spec.pop("window", None)
        spec.pop("validators", None)
        spec["light"] = light
        if old.get("history_check"):
            spec["history_check"]=old["history_check"]
        if old.get("ingestion_mode") in ("recovery","backfill"):
            # A replay cannot postpone a real poll or install historical validators.
            old={key:value for key,value in old.items() if key in ("failures","next_retry")}
        if spec.get("adapter") in ("statistics","hkfinance","treasury") and db is not None:
            spec["release_times"]={r["url"]:r["published_at"] for payload, in db.execute(
                "SELECT payload FROM entries WHERE kind='news' AND payload LIKE ?",("%"+name+"%",))
                if (r:=json.loads(payload)).get("published_at") and name in r.get("sources",[])}
        if policy.get("news_mode") in ("recovery","backfill"):
            spec["window"]=policy["feed_days"]
            continue
        spec["replay_from"] = old.get("replay_from")
        if old.get("last_success") and not old.get("failures"):
            last = datetime.fromisoformat(old["last_success"])
            spec["window"] = min(policy["feed_days"], max(3, (now.date() - last.date()).days + 2))
        elif light and not old.get("failures"):
            spec["window"] = min(policy["feed_days"], 3)
        # The public archive intentionally omits raw excerpts. A metadata-only
        # poll must not cause a 304 on the next evidence pass for this outlet.
        if not light and spec["replay_from"]:
            previous = date.fromisoformat(spec["replay_from"])
            spec["window"] = min(policy["feed_days"], max(spec.get("window", policy["feed_days"]),
                                                          (now.date() - previous).days + 2))
            continue
        # Force a full refresh daily, on window expansion or after any failure.
        parsed = old.get("last_parsed")
        if (parsed and not old.get("failures") and old.get("feed_url") and
                old.get("feed_days", 0) >= spec.get("window", policy["feed_days"]) and
                now - datetime.fromisoformat(parsed) < timedelta(hours=24)):
            spec["validators"] = feed_validators(old.get("validators", {}))


def feed_health(policy, name, scans, stamp, state):
    """Keep collection, relevant records, newly indexed items and unchanged feeds distinct."""
    spec = policy["sources"][name]
    if spec["kind"] != "news":
        return
    state.update(source_id=name, display_name=spec["label"], homepage=spec.get("homepage"),
                 feed_url=spec["url"], source_type=spec.get("source_type", "official"),
                 language=spec.get("language", "en"), organization=spec.get("org", spec["label"]),
                 category=spec.get("category"), priority=spec.get("priority", 2), enabled=True,
                 last_attempt_at=state.get("checked_at", stamp), last_success_at=state.get("last_success"),
                 last_content_at=state.get("latest_content"), failure_count=state.get("failures", 0),
                 last_error=next(iter(state.get("errors", {})), None), next_retry_at=state.get("next_retry"),
                 earliest_visible=min((s["earliest"] for s in scans if s.get("earliest")),default=None),
                 parsed_count=sum(s.get("total") or 0 for s in scans),
                 relevant_count=sum(s.get("kept", 0) for s in scans),
                 feed_days=spec.get("window", policy["feed_days"]))
    # Record only status codes, never validators, payloads or request identifiers.
    calls=[c for scan in scans for c in scan.get("calls",[])]
    if spec.get("release"):
        pause = max((c.get("release_pause", 0) for c in calls), default=0)
        if pause:
            state["release_pause"] = pause
    state["http_status"]=next((c["status"] for c in reversed(calls)
                               if c.get("status") and c.get("url","").split("?")[0]==spec["url"].split("?")[0]),
                              calls[0].get("status") if calls else None)
    for key in ("parse_failure","policy_failure"):
        failure=next((scan[key] for scan in scans if scan.get(key)),None)
        if failure:
            state[key]=failure
    if spec.get("history_check"):
        state["history_check"]=spec["history_check"]
    if any(s.get("excluded_rights") for s in scans):
        state["excluded_rights"]=sum(s.get("excluded_rights",0) for s in scans)
    replay = spec.get("replay_from")
    for scan in scans:
        if spec.get("light") and (state.get("added") or state.get("changed") or
                                  "added" not in state and scan.get("kept")):
            replay = min(replay or scan["start"], scan["start"])
        elif not spec.get("light") and scan["status"] == "ok":
            replay = None
        if scan["status"] == "unchanged":
            state.update(state="unchanged", validators=spec.get("validators", {}))
        elif scan["status"] == "ok" and scan.get("calls"):
            state["validators"] = next((c.get("validators",{}) for c in scan["calls"] if c.get("url")==spec["url"]),scan["calls"][0].get("validators",{}))
    if replay:
        state["replay_from"] = replay
    else:
        state.pop("replay_from", None)


class BudgetError(Exception):
    pass


def category(exc):
    reason = getattr(exc, "reason", exc)
    if isinstance(exc, HTTPError):
        return {401:"denied",403:"denied",408:"timeout",429:"throttled",444:"upstream"}.get(
            exc.code, "upstream" if exc.code >= 500 else "configuration")
    for cls, name in [(BudgetError,"budget"), (socket.gaierror,"dns"),
                      (ssl.SSLError,"tls"), (TimeoutError,"timeout"),
                      ((HTTPException,OSError),"network")]:
        if isinstance(reason, cls):
            return name
    return "parse"


def retry_seconds(value):
    if value.isdigit():
        return min(86400 * 365, int(value[:12]))
    try:
        return max(0, int((parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())+1)
    except (ValueError, TypeError, OverflowError):
        return 300 if value else 0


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


_arxiv_lock=threading.Lock()
_arxiv_next=0.0


class Client:
    def __init__(self, policy):
        self.policy = policy
        self.next_time = {}
        self.blocked = {}
        self.cache = {}
        self.calls = []
        self.started = time.monotonic()

    def get(self, name, params=None, route=""):
        global _arxiv_next
        if name!="arxiv":
            return self.request(name,params,route)
        key=(route,urlencode(sorted((params or {}).items())))
        with _arxiv_lock:
            if key not in self.cache:
                self.next_time[name]=max(self.next_time.get(name,0),_arxiv_next)
                try:
                    self.cache[key]=self.request(name,params,route)
                finally:
                    _arxiv_next=max(_arxiv_next,self.next_time.get(name,0))
            return self.cache[key]

    def request(self,name,params,route):
        spec = self.policy["sources"][name]
        if name in self.blocked:
            raise self.blocked[name]
        url = urljoin(spec["url"], route)
        if params:
            url += ("&" if "?" in url else "?") + urlencode(params)
        req = Request(url, headers={"User-Agent": "PaperFathom/1 (+https://github.com/lijy115/PaperFathom)"})
        if name == "crossref":
            req.add_header("Accept-Encoding", "gzip")
        if spec["kind"] == "news" and url == spec["url"] and name!="ustreasury":
            for key, value in feed_validators(spec.get("validators", {})).items():
                req.add_header("If-None-Match" if key == "ETag" else "If-Modified-Since", value)
        retries = spec.get("retries",self.policy["retries"])
        for attempt in range(1 + retries):
            if (len(self.calls) >= self.policy.get("request_budget", 100)
                    or time.monotonic()-self.started > self.policy.get("time_budget", 390)):
                raise BudgetError()
            wait=max(0, self.next_time.get(name, 0) - time.monotonic())
            if time.monotonic()-self.started+wait >= self.policy.get("time_budget",390):
                raise BudgetError()
            time.sleep(wait)
            # Cursor tokens are short-lived transport details, never durable bookmarks.
            call = {"url": re.sub(r"([?&]cursor=)[^&]*",r"\1omitted",url), "attempt": attempt+1,
                    "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            self.calls.append(call)
            delay = max(6,spec["delay"])+random.random() if name=="arxiv" else spec["delay"]
            try:
                opener=urlopen
                if name=="ustreasury":
                    from .bulletin import Direct
                    from urllib.request import build_opener
                    opener=build_opener(Direct).open
                with opener(req, timeout=spec.get("timeout",self.policy["timeout"])) as response:
                    if name=="ustreasury" and (response.headers.get_content_type()!="application/json"
                            or re.search("noai|noindex|nosnippet",response.headers.get("X-Robots-Tag",""),re.I)):
                        raise ValueError("invalid fiscal response")
                    call["status"] = response.status
                    if spec["kind"] == "news":
                        call["validators"] = feed_validators(response.headers)
                        if pause := release_quota(spec, response.status, response.headers):
                            call["release_pause"] = pause
                    return decode_body(response.read(12_000_001))
            except (OSError, HTTPError, HTTPException) as exc:
                call["error"] = error_code(exc)
                retry = 2 ** (attempt+1) + random.uniform(.2, 1.5)
                if isinstance(exc, HTTPError):
                    call["status"] = exc.code
                    wait = retry_seconds((exc.headers or {}).get("Retry-After", ""))
                    if pause := release_quota(spec, exc.code, exc.headers):
                        call["release_pause"] = pause
                        wait = max(wait, pause - int(time.time()))
                    call["retry_after"] = wait
                    if name == "hf" and exc.code == 400 and b"must be less than or equal to" in exc.read(512):
                        call["date_unavailable"] = True
                    exc.close()
                    if wait > 60 or (exc.code == 429 and (spec["kind"] == "news" or
                                                         (name == "arxiv" and self.policy.get("incremental")))):
                        self.blocked[name] = exc
                        raise
                    retry = max(retry, wait)
                    if exc.code not in (408, 429, 500, 502, 503, 504):
                        if exc.code in (401, 403):
                            self.blocked[name] = exc
                        raise
                delay = max(delay, retry)
                if attempt == retries:
                    self.blocked[name] = exc
                    raise
            finally:
                self.next_time[name] = time.monotonic() + delay


def crossref_query(client,query,start,end):
    filters=f"from-pub-date:{start},until-pub-date:{end}"
    params={"query.title":query}
    if query.startswith("ISSN "):
        filters+=",issn:"+query[5:]+",type:journal-article"
        params={}
    elif query.startswith("CONF "):
        name_of_event=query[5:]
        # AAAI deposits its proceedings as a serial, even for the technical tracks.
        if name_of_event=="AAAI Conference on Artificial Intelligence":
            return {},filters+",issn:2374-3468,type:journal-article"
        # Only exact, verified proceedings titles for their own year, on every page.
        settings=getattr(client,"policy",None)
        if isinstance(settings,dict) and start.year==end.year:
            title=settings.get("verified_containers",{}).get(str(start.year),{}).get(name_of_event)
            if title:
                filters+=",container-title:"+title
                if name_of_event=="Medical Image Computing and Computer Assisted Intervention":
                    return {},filters+",type:book-chapter"
        medical="Medical Image Computing" in name_of_event
        filters+=",type:"+("book-chapter" if medical or "European Conference" in name_of_event else "proceedings-article")
        params={"query.container-title":name_of_event,"query.title":"medical image segmentation" if medical
                else "remote sensing foundation model" if "Geoscience" in name_of_event else "vision language model"}
    elif query.casefold() in ("computer vision","world model","hyperspectral image classification"):
        params={"query.title":'"'+query+'"'}
    return params,filters


CROSSREF_FIELDS = ("DOI,title,URL,ISSN,container-title,author,abstract,publisher,type,"
                   "published,published-online,published-print,volume,issue,update-to")


def crossref_walk(client, query, start, end, audit, append, *, created=None):
    """Walk a stable query. Replaying a prefix is safer than reusing a stale server cursor."""
    params,filters=crossref_query(client,query,start,end)
    config=client.policy.get("crossref_walk",{})
    size=config.get("venue_rows" if query.startswith("CONF ") else "rows",client.policy["page_size"])
    if audit["resume"] and not query.startswith("CONF "):
        size=config.get("retry_rows",size)
    pages=config.get("retry_pages" if audit["resume"] else "pages",client.policy["pages"])
    if (client.policy.get("primary_sweep") and not audit["resume"]
            and not query.startswith(("CONF ", "ISSN "))):
        size=config.get("retry_rows",size)
        pages=config.get("primary_pages",pages)
    if created:
        # Inclusive UTC creation dates subdivide a single publication day without
        # changing its title, venue or publication-date constraints.
        if created[0]:
            filters+=",from-created-date:"+created[0]
        if created[1]:
            filters+=",until-created-date:"+created[1]
        size=config.get("slice_rows",size)
        pages=config.get("slice_pages",pages)
        if created[0] and created[0]==created[1]:
            size=max(size,config.get("dense_rows",size))
            pages=max(pages,config.get("dense_pages",pages))
    # A saved offset may have used a different sort. Revisit that prefix under the
    # new sort and let the existing DOI registry reconcile it with previous hits.
    pages+=audit["offset"]//size
    # A short last page from a prior walk can otherwise strand the last probe.
    if audit["offset"] and audit["resume"]:
        pages+=1
    args=dict(params,filter=filters,rows=size,sort="created",order="desc",select=CROSSREF_FIELDS)
    if created:
        args["select"]+=",created"
    fingerprint=hashlib.sha256(json.dumps(args,sort_keys=True).encode()).hexdigest()
    audit.update(query_key=fingerprint,walk="cursor",limited=True,position=0,totals=[],pages=0)
    seen=set()
    digest=hashlib.sha256()
    cursor="*"
    page=restarts=shorts=0
    replay=False
    while page<pages:
        try:
            raw=client.get("crossref",dict(args,cursor=cursor))
        except HTTPError as exc:
            if cursor=="*" or exc.code not in (400,404,410) or restarts:
                raise
            cursor="*"
            restarts+=1
            replay=True
            audit["relocated"]=True
            page=0
            continue
        message=json.loads(raw)["message"]
        items=message["items"]
        total=int(message["total-results"])
        if not isinstance(items,list) or total<0 or len(items)>size:
            raise ValueError("invalid result page")
        page+=1
        audit["pages"]+=1
        audit["total"]=total
        if audit["totals"][-1:]!=[total]:
            audit["totals"].append(total)
        ids=[str(item.get("DOI") or "").strip().casefold() for item in items]
        if created:
            for item in items:
                value=cross_date(item,"created")
                if (not value or str(date.fromisoformat(value))!=value or created[0] and value<created[0]
                        or created[1] and value>created[1]):
                    raise ValueError("outside deposit interval")
        if any(not key for key in ids):
            raise ValueError("missing identifier")
        fresh=[]
        for key,row in zip(ids,parse_crossref(raw)):
            if key not in seen:
                seen.add(key)
                digest.update((key+"\n").encode())
                fresh.append(row)
        if items and not fresh and not replay:
            audit["error"]="repeated_page"
            break
        if fresh:
            append(fresh,page)
            replay=False
        audit.update(position=len(seen),receipt=digest.hexdigest())
        # A full page, even when it reaches the advertised total, needs a terminal probe.
        if len(items)<size:
            if len(seen)==total and len(audit["totals"])==1:
                audit.update(limited=False,terminal="short" if items else "empty")
                return
            # A proxy may return a nonterminal short page. Follow a real continuation
            # once, with the same query, while requiring exact unique DOI coverage.
            if (items and len(seen)<total and len(audit["totals"])==1 and not shorts
                    and message.get("next-cursor")):
                shorts+=1
                audit["short_probe"]=True
                pages+=1
            else:
                audit["error"]="total_changed" if len(audit["totals"])>1 else "short_page"
                break
        cursor=message.get("next-cursor")
        if not cursor:
            audit["error"]="missing_cursor"
            break
        if start!=end and page==1 and total>size*pages and config.get("split",True):
            audit["split"]=True
            break
    if audit.get("error"):
        audit["status"]="partial" if seen else "failed"


def crossref_day(client, query, day, audit, append):
    """Reconcile disjoint deposit intervals across runners before closing a busy day."""
    params,filters=crossref_query(client,query,day,day)
    key=hashlib.sha256(json.dumps([params,filters],sort_keys=True).encode()).hexdigest()
    config=client.policy["crossref_walk"]
    previous=client.policy.get("deposit_checkpoint") or {}
    if previous.get("query_key")!=key:
        previous={}
    completed=list(previous.get("completed",[]))
    left=""
    for proof in completed:
        if (proof["from"]!=left or not proof["terminal"] or not proof["receipt"]
                or proof["total"]<0 or left and proof["to"] and proof["to"]<left):
            raise ValueError("non-contiguous deposit history")
        left=str(date.fromisoformat(proof["to"])+timedelta(days=1)) if proof["to"] else None
    checkpoint=dict(query_key=key,completed=completed)
    progress=sum(x["total"] for x in completed)
    audit.update(walk="cursor",query_key=key,partitions=checkpoint,position=progress,
                 limited=True,pages=0,totals=[])
    right=previous.get("until",str(day-timedelta(days=90)) if not completed else "")
    for _ in range(config.get("slices_per_run",3)):
        if left is None:
            break
        if left and right and date.fromisoformat(right)<date.fromisoformat(left):
            raise ValueError("inverted deposit interval")
        checkpoint["until"]=right
        part=dict(offset=0,resume=True,status="ok")
        crossref_walk(client,query,day,day,part,append,created=(left,right))
        audit["pages"]+=part["pages"]
        if part["limited"]:
            # Make a large deposit range smaller without forgetting completed siblings.
            if left!=right and len(completed)<128:
                lower=date.fromisoformat(left) if left else date.fromisoformat(right)-timedelta(days=730)
                upper=date.fromisoformat(right) if right else max(day,datetime.now(timezone.utc).date())
                if lower<upper:
                    checkpoint["until"]=str(lower+(upper-lower)//2)
            if part.get("error"):
                audit.update(error=part["error"],status="partial")
            return
        proof={"from":left,"to":right,"total":part["total"],"receipt":part["receipt"],
               "query_key":part["query_key"],"terminal":part["terminal"],"pages":part["pages"]}
        completed.append(proof)
        progress+=part["total"]
        audit.update(position=progress)
        left=str(date.fromisoformat(right)+timedelta(days=1)) if right else None
        right=""
        checkpoint.pop("until",None)
    if left is not None:
        return
    # Recheck the unsliced denominator. A changing parent never becomes a false zero.
    check=json.loads(client.get("crossref",dict(params,filter=filters,rows=0)))["message"]
    total=int(check["total-results"])
    audit.update(total=total,totals=[total])
    if progress!=total:
        audit.update(status="partial",error="total_changed")
        audit["partitions"]={}
        return
    audit.update(limited=False,terminal="partitioned",
                 receipt=hashlib.sha256(json.dumps(completed,sort_keys=True).encode()).hexdigest())


def paper_page(client, name, query, start, end, n, offset):
    if name == "arxiv":
        # Full-record matches can come solely from a subject category (e.g. cs.CV).
        categories = " OR ".join("cat:"+c for c in ("cs.CV","cs.LG","cs.AI","cs.CL","cs.RO","cs.MM","eess.IV"))
        expr = (f'({categories}) AND (ti:"{query}" OR abs:"{query}") AND '
                f'submittedDate:[{start:%Y%m%d}0000 TO {end:%Y%m%d}2359]')
        if query=="category/cs.CV":
            expr=f'cat:cs.CV AND submittedDate:[{start:%Y%m%d}0000 TO {end:%Y%m%d}2359]'
        raw = client.get(name, dict(search_query=expr, sortBy="submittedDate",
                                    sortOrder="descending", start=offset, max_results=n))
        return list(parse_arxiv(raw)), int(ET.fromstring(raw).findtext("{*}totalResults"))
    if name == "crossref":
        params,filters=crossref_query(client,query,start,end)
        keyed=query.startswith("ISSN ")
        args=dict(params,filter=filters,rows=n,sort="created" if keyed else "relevance" if query.startswith("CONF ") else "published",order="desc")
        if keyed and not offset:
            args["cursor"]="*"
        elif keyed and getattr(client,"journal_cursor",None)==(filters,offset):
            args["cursor"]=client.cursor_mark
        else:
            # Old cursors expire. Across runs resume by window and exact offset.
            args["offset"]=offset
        raw=client.get(name,args)
        record=json.loads(raw)["message"]
        if keyed:
            marker=record.get("next-cursor")
            client.journal_cursor=(filters,offset+len(record["items"])) if marker else None
            client.cursor_mark=marker
        return list(parse_crossref(raw)),int(record["total-results"])
    if name=="epmc":
        # Use the cursor returned by Europe PMC to walk to the requested offset.
        mark,skipped = "*",0
        while True:
            limit = min(n,offset-skipped) if skipped<offset else n
            data = json.loads(client.get(name,dict(query=f'TITLE_ABS:"{query}" AND FIRST_PDATE:[{start} TO {end}]',
                                                    format="json",pageSize=limit,cursorMark=mark)))
            total = int(data["hitCount"])
            entries = data["resultList"]["result"]
            if skipped>=offset or skipped+len(entries)>=total:
                break
            if not entries or data.get("nextCursorMark")==mark:
                raise ValueError("cursor stopped")
            mark = data["nextCursorMark"]
            skipped += len(entries)
        if skipped<offset:
            return [],total
        return list(parse_epmc(entries)),total
    if name != "pubmed":
        raise ValueError("adapter")
    params = dict(db="pubmed", term=f'"{query}"[Title/Abstract]', mindate=start.strftime("%Y/%m/%d"),
                  maxdate=end.strftime("%Y/%m/%d"), datetype="pdat", retstart=offset,
                  retmax=n, sort="pub date", retmode="json", tool="PaperFathom")
    journal=query.startswith("ISSN ")
    if journal:
        params["term"]=(f'"{query[5:]}"[Journal] AND ("Diagnostic Imaging"[MeSH Terms] OR '
                        '"medical image"[Title/Abstract] OR segmentation[Title/Abstract] OR '
                        '"vision language"[Title/Abstract]) NOT editorial[Publication Type]')
    result = json.loads(client.get(name, params, "esearch.fcgi"))["esearchresult"]
    if not journal and not int(result["count"]) and len(query.split()) > 1:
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
            item.update(_position=(0 if audit.get("walk") else offset)+len(rows)+1, _page=page,
                        _at=client.calls[-1]["at"] if client.calls else None)
            rows.append(item)
    previous = len(client.calls)
    page_size = client.policy["page_size"]
    pages = client.policy.get("pages",1)
    primary=client.policy.get("primary_sweep") and not (query or "").startswith("ISSN ")
    if name=="arxiv" and (resume or primary):
        pages=max(pages,spec.get("resume_pages" if resume else "primary_pages",pages))
    if (resume or primary) and name in ("hf","pubmed"):
        pages=spec.get("resume_pages" if resume else "primary_pages",pages)
        if name=="pubmed":
            page_size=spec.get("resume_size",page_size)
    try:
        if spec["kind"] == "news":
            if spec.get("window"):
                start = end - timedelta(days=spec["window"] - 1)
                audit["start"] = str(start)
            if spec.get("adapter")=="hkfinance":
                params=dict(lang="tc",official="fs",type="press",start=start.strftime("%Y%m%d"),end=end.strftime("%Y%m%d"))
                if name=="hktreasury":
                    params.pop("official")
                data=list(fiscal_releases(client,name,client.get(name,params),start,end,audit))
            elif spec.get("adapter")=="us_fiscal":
                data=us_fiscal(client,name,start,end,audit)
            elif spec.get("adapter")=="indicators":
                data=euro_indicators(client,name)
            elif spec.get("adapter")=="treasury":
                data=list(treasury_releases(client,name,client.get(name),start,audit))
            elif spec.get("adapter")=="statistics":
                payload=client.get(name)
                data=list(national_statistics(client,name,payload,start,end,audit))
            else:
                payload=client.get(name)
                data=list(parse_releases(payload, spec["url"]) if spec.get("release") else parse_rss(payload))
            if name=="ecbwire":
                audit["channel_size"]=len(data)
                data=[item for item in data if re.search(r"/press/pr/date/",item.get("url") or "")]
            audit["total"] = len(data)
            if not data and not spec.get("release") and not (spec.get("adapter")=="hkfinance"
                    or spec.get("adapter")=="statistics" and audit.get("channel_size")
                    or spec.get("adapter")=="treasury" and audit.get("channel_size") and not audit["warnings"]):
                raise ValueError("empty feed")
            now = datetime.now(timezone.utc)
            dated = []
            for row in data:
                if spec.get("release") and not re.search(r"github\.com/[^/]+/[^/]+/releases/tag/",row["url"] or ""):
                    continue
                if not row["published_at"]:
                    audit["warnings"].append("unknown publication date")
                elif datetime.fromisoformat(row["published_at"]) > now:
                    audit["warnings"].append("future publication date")
                elif row["title"] and row["url"] and not contains_contact(row["title"] + " " + row["url"]):
                    dated.append(row["published_at"])
                    if start <= date.fromisoformat(row["published_at"][:10]) <= end:
                        if contains_contact(row["abstract"]):
                            row["abstract"] = ""
                        row["ingestion_mode"]=client.policy.get("news_mode","incremental")
                        if (row["ingestion_mode"] in ("recovery","backfill") or
                                now-datetime.fromisoformat(row["published_at"])>=timedelta(days=1)):
                            row["backfill"]=True
                        append([row], 1)
                else:
                    audit["warnings"].append("missing title or link")
            if not dated and data:
                raise ValueError("invalid feed")
            audit["latest"] = max(dated, default=None)
            audit["earliest"] = min(dated, default=None)
        elif name == "crossref":
            threshold=client.policy.get("crossref_walk",{}).get("partition_after")
            if (threshold and resume and start==end
                    and (offset>=threshold or client.policy.get("deposit_checkpoint")
                         or client.policy.get("partition_retry"))):
                crossref_day(client,query,start,audit,append)
            else:
                crossref_walk(client,query,start,end,audit,append)
        elif name == "hf":
            for i in range((end-start).days+1):
                day = end - timedelta(days=i)
                seen=set()
                for p in range(offset//50, offset//50 + pages):
                    batch = list(parse_hf(client.get(name, dict(date=str(day), p=p, limit=50))))
                    ids={item["arxiv_id"] for item in batch}
                    if seen.intersection(ids) or ((resume or primary) and len(ids)!=len(batch)):
                        audit.update(error="repeated_page",limited=True)
                        audit["warnings"].append("overlapping daily pages")
                        break
                    seen.update(ids)
                    append(batch, p+1)
                    if len(batch) < 50:
                        break
                else:
                    audit["limited"] = True
        else:
            seen=set()
            for p in range(pages):
                batch, total = paper_page(client, name, query, start, end, page_size, offset+p*page_size)
                if name in ("pubmed","arxiv") and (resume or primary):
                    ids=({item["pmid"] for item in batch} if name=="pubmed" else
                         {item["arxiv_id"].split("v",1)[0] for item in batch})
                    if len(ids)!=len(batch) or seen.intersection(ids):
                        audit.update(error="repeated_page",limited=True)
                        audit["warnings"].append("overlapping arXiv pages" if name=="arxiv" else "overlapping PubMed pages")
                        break
                    if (p and total!=audit["total"]) or offset+len(rows)+len(batch)>total:
                        audit.update(error="total_changed",limited=True)
                        audit["warnings"].append("arXiv count changed" if name=="arxiv" else "PubMed count changed")
                        break
                    seen.update(ids)
                append(batch, offset//page_size+p+1)
                audit["total"] = total
                if offset + len(rows) >= total:
                    break
                if len(batch) < page_size:
                    audit["warnings"].append("short page")
                    break
            audit["limited"] = audit["limited"] or offset + len(rows) < total
    except (BudgetError, OSError, ValueError, TypeError, IndexError, KeyError, AttributeError,
            HTTPException, ET.ParseError) as exc:
        if isinstance(exc,HTTPError) and exc.code==304 and spec["kind"]=="news" and name!="ustreasury":
            audit.update(status="unchanged",calls=client.calls[previous:],returned=0,
                         completed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            return [],audit
        audit["error"] = category(exc)
        if (isinstance(exc, HTTPError) and exc.code == 403 and len(client.calls) > previous
                and client.calls[-1].get("release_pause")):
            audit["error"] = "throttled"
        if spec["kind"]=="news" and isinstance(exc,PublisherPolicyError):
            reason=str(exc)
            audit["policy_failure"]=reason if re.fullmatch(r"robots_http_\d{3}|robots_unavailable",reason) else "robots_unavailable"
            audit["error"]="policy_unavailable"
        elif spec["kind"]=="news" and audit["error"]=="parse":
            audit["parse_failure"]=("invalid_xml" if isinstance(exc,ET.ParseError) else
                                    "invalid_json" if isinstance(exc,json.JSONDecodeError) else
                                    "invalid_encoding" if isinstance(exc,UnicodeError) else
                                    "unexpected_channel" if str(exc) in {"RSS channel","statistics channel"} else
                                    "empty_channel" if str(exc)=="empty feed" else
                                    "no_dated_entries" if str(exc)=="invalid feed" else "invalid_record")
        if len(client.calls) > previous and client.calls[-1].get("date_unavailable"):
            audit["error"] = "listing_delay"
        audit["warnings"].append(error_code(exc))
        audit["status"] = "partial" if rows else "failed"
    audit["calls"] = client.calls[previous:]
    if not audit["calls"] and audit.get("error"):
        audit["deferred"] = True
    audit["completed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    audit["returned"] = len(rows)
    if "latest" not in audit:
        audit["latest"]=max((s for r in rows if (s:=r.get("published_at") or r.get("first_public_at"))
                             and len(s)>=10 and s[:10]<=str(end)),default=None)
    valid = []
    for x in rows:
        if not x["title"] or not x["url"] or not re.fullmatch(r'https?://[^\s<>]+', x["url"]):
            if audit.get("walk"):
                audit["invalid_records"]=audit.get("invalid_records",0)+1
            else:
                audit["warnings"].append("missing title or link")
            continue
        x["source"] = name
        valid.append(x)
    if audit["warnings"] and audit["status"] == "ok":
        audit["status"] = "partial"
    return valid, audit


# A licence for a metadata feed alone does not grant translation rights.
def open_by(links):
    return any(re.fullmatch(r"https?://creativecommons\.org/licenses/by/4\.0(?:/legalcode)?/?",
                            link or "", re.I) for link in links)


def pmc_permission(document,doi):
    """Require a single matching article and a machine-readable BY 4.0 grant."""
    root=ET.fromstring(document)
    records=root.findall("./front/article-meta")
    if len(records)!=1 or root.get("article-type") in ("retraction","correction","expression-of-concern"):
        return False
    meta=records[0]
    href="{http://www.w3.org/1999/xlink}href"
    licenses=meta.findall("permissions/license")
    links=[node.get(href) for license in licenses for node in license.iter() if node.get(href)]
    grants=[url for url in links if "creativecommons.org/licenses/" in url.lower()]
    return (root.tag=="article" and doi and
            [(n.text or "").strip().lower() for n in meta.findall("article-id[@pub-id-type='doi']")]==[doi.lower()]
            and len(licenses)==1 and bool(grants) and all(open_by([url]) for url in grants))


def material_checks(folder, meta=None):
    """Keep supplementary request receipts separate from successful date-window scans."""
    from .ai import read_checked
    if meta is None:
        path=folder/"public/coverage.json"
        meta=json.loads(path.read_bytes())["meta"] if path.is_file() else {}
    result={}
    for group in (meta.get("material_checks",{}),read_checked(folder/"material-checks.json")):
        for host,receipt in group.items():
            if host not in ("crossref","epmc","datacite","acl","arxiv","arxiv_index","pmc_fm","pmlr"):
                raise ValueError("unknown material host")
            stamp=datetime.fromisoformat(receipt["checked_at"])
            extra=set()
            if host=="arxiv_index":
                extra={"advanced","observed","pending"}
                pending=receipt.get("pending")
                if (not isinstance(pending,list) or not all(isinstance(v,str) and re.fullmatch(r"paper-[a-f0-9]{24}",v) for v in pending)
                        or len(pending)!=len(set(pending)) or any(type(receipt.get(k)) is not int or receipt[k]<0
                            for k in ("advanced","observed","requested","matched"))
                        or not receipt["advanced"]+receipt["observed"]<=receipt["matched"]<=receipt["requested"]):
                    raise ValueError("invalid arXiv version receipt")
            if not stamp.tzinfo or set(receipt)-extra-{"checked_at","batches","requested","matched","errors",
                                                  "error","http","next_retry","last_id"}:
                raise ValueError("invalid material receipt")
            if any(type(receipt.get(k)) is not int or receipt[k]<0 for k in ("batches","requested","matched","errors")):
                raise ValueError("invalid material counters")
            if receipt.get("error") not in (None,"throttled","denied","network","timeout","dns","tls",
                                             "parse","configuration","upstream","budget"):
                raise ValueError("invalid material error")
            if "http" in receipt and (type(receipt["http"]) is not int or not 100<=receipt["http"]<=599):
                raise ValueError("invalid material response")
            if receipt.get("last_id") and not re.fullmatch(r"paper-[a-f0-9]{24}",receipt["last_id"]):
                raise ValueError("invalid material cursor")
            if receipt.get("next_retry") and not datetime.fromisoformat(receipt["next_retry"]).tzinfo:
                raise ValueError("invalid retry time")
            if host not in result or stamp >= datetime.fromisoformat(result[host]["checked_at"]):
                result[host]=receipt
    return result


def material_blocked(checks, host, health=None, now=None):
    """Observe a shared host's cooldown without treating an old receipt as a poll."""
    now=now or datetime.now(timezone.utc)
    states=[checks.get(host,{})]
    if host in ("arxiv","arxiv_index"):
        states.append(checks.get("arxiv" if host=="arxiv_index" else "arxiv_index",{}))
    if health and host in ("crossref","epmc","arxiv","arxiv_index"):
        origin=health.get("arxiv" if host=="arxiv_index" else host,{})
        if origin.get("retry_after") or set(origin.get("errors",{})) & {
                "throttled","denied","upstream","timeout","network"}:
            states.append(origin)
    return any(r.get("next_retry") and now<datetime.fromisoformat(r["next_retry"]) for r in states)


def material_batch(checks, host, count, earlier=None):
    state=earlier if earlier is not None else dict(batches=0,requested=0,matched=0,errors=0)
    state["batches"]+=1
    state["requested"]+=count
    state["checked_at"]=datetime.now(timezone.utc).isoformat(timespec="seconds")
    checks[host]=state
    return state


def material_failure(state, exc):
    """Stop only the affected host. Never export exception text or a query URL."""
    state["errors"]+=1
    state["error"]=category(exc)
    delay=0
    if isinstance(exc,HTTPError):
        state["http"]=exc.code
        delay=retry_seconds((exc.headers or {}).get("Retry-After","").strip())
        if exc.code in (401,403,429,408) or exc.code>=500:
            delay=max(delay,86400 if exc.code in (401,403) else 3600 if exc.code==429 else 600)
    if state["errors"]>=3 and state["errors"]==state["batches"]:
        delay=max(delay,600)
    if delay:
        state["next_retry"]=(datetime.now(timezone.utc)+timedelta(seconds=delay)).isoformat(timespec="seconds")
        return True
    return False


def rotate_material(todo, checks, host, limit):
    if material_blocked(checks,host):
        return []
    last=checks.get(host,{}).get("last_id")
    start=next((i+1 for i,r in enumerate(todo) if last and r.get("id")==last),0)
    return (todo[start:]+todo[:start])[:limit]


def pmc_request_id(pmcid):
    if not re.fullmatch(r"PMC[1-9][0-9]{0,11}",pmcid):
        raise ValueError("invalid article id")
    identifier="oai:pubmedcentral.nih.gov:"+pmcid[3:]
    endpoint="https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&identifier="+identifier+"&metadataPrefix=pmc_fm"
    return identifier,endpoint


def pmc_front(pmcid,doi,*,deadline=None,opener=None,delay=1.2):
    """Read one exact OAI-PMH front-matter record. Never fetch a paper to check its license."""
    identifier,endpoint=pmc_request_id(pmcid)
    if deadline is not None and time.monotonic()+delay+1>=deadline:
        raise BudgetError("article check budget")
    time.sleep(delay)
    timeout=20 if deadline is None else max(1,min(20,deadline-time.monotonic()))
    req=Request(endpoint,headers={"User-Agent":"PaperFathom/2.6 (+https://lijy115.github.io/PaperFathom/)",
                                  "Accept":"application/xml, text/xml","Accept-Encoding":"gzip, deflate"})
    cap=1_500_000
    with (opener or urlopen)(req,timeout=timeout) as response:
        if response.geturl()!=endpoint or response.status!=200:
            raise ValueError("unexpected permission response")
        raw=response.read(cap+1)
        coding=response.headers.get("Content-Encoding","identity").lower()
    if len(raw)>cap or coding not in ("deflate","identity","gzip"):
        raise ValueError("response policy")
    if coding=="deflate":
        decoder=zlib.decompressobj()
        try:
            raw=decoder.decompress(raw,cap+1)
        except zlib.error as exc:
            raise ValueError("invalid deflate") from exc
        if not decoder.eof or decoder.unconsumed_tail or decoder.unused_data:
            raise ValueError("invalid deflate")
    raw=decode_body(raw,cap)
    if b"<!DOCTYPE" in raw or b"\0" in raw:
        raise ValueError("invalid article metadata")
    doc=ET.fromstring(raw.decode("utf8"))
    ns="{http://www.openarchives.org/OAI/2.0/}"
    jats="{https://jats.nlm.nih.gov/ns/archiving/1.4/}"
    records=doc.findall(ns+"GetRecord/"+ns+"record")
    if doc.tag!=ns+"OAI-PMH" or len(records)!=1 or doc.find(ns+"error") is not None:
        raise ValueError("missing article metadata")
    headers=records[0].findall(ns+"header")
    metadata=records[0].findall(ns+"metadata")
    if (len(headers)!=1 or headers[0].get("status") or
            [i.text for i in headers[0].findall(ns+"identifier")]!=[identifier] or
            len(metadata)!=1 or len(metadata[0])!=1 or metadata[0][0].tag!=jats+"article"):
        raise ValueError("mismatched article metadata")
    article=metadata[0][0]
    if [e.tag for e in article]!=[jats+"front"]:
        raise ValueError("unexpected article content")
    for element in article.iter():
        if element.tag.startswith(jats):
            element.tag=element.tag[len(jats):]
    ids=article.findall("front/article-meta/article-id")
    if ([e.text for e in ids if e.get("pub-id-type")=="pmcid"]!=[pmcid] or
            [(e.text or "").strip().lower() for e in ids if e.get("pub-id-type")=="doi"]!=[doi.lower()]):
        raise ValueError("mismatched article identity")
    return pmc_permission(ET.tostring(article,encoding="utf-8"),doi)


def article_approver(pending,checks,deadline,deferred):
    """Keep PMC failure or rate limiting independent of Europe PMC discovery."""
    from .bulletin import Direct,robot_rules,read_public
    from urllib.request import build_opener
    state=policy=None
    paused=material_blocked(checks,"pmc_fm")
    opener=build_opener(Direct).open
    def check(key,pmcid):
        nonlocal state,policy,paused
        deferred.add(key)
        if paused or time.monotonic()+3>=deadline or (state and state["requested"]>=60):
            return None
        state=material_batch(checks,"pmc_fm",1,state)
        try:
            if policy is None:
                policy,reason=robot_rules("pmc.ncbi.nlm.nih.gov",read_public)
                if reason:
                    raise ValueError("publisher policy "+reason)
            _,url=pmc_request_id(pmcid)
            if not policy.can_fetch("PaperFathom",url):
                raise ValueError("publisher policy restricted")
            granted=pmc_front(pmcid,key,deadline=deadline,opener=opener,delay=max(1.2,policy.crawl_delay("PaperFathom") or 0))
            deferred.remove(key)
            state["matched"]+=int(bool(granted))
            return granted
        except (OSError,HTTPException,ValueError,BudgetError,ET.ParseError) as exc:
            uid=pending[key].get("id")
            if re.fullmatch(r"paper-[a-f0-9]{24}",uid or ""):
                state["last_id"]=uid
            paused=material_failure(state,exc)
            if isinstance(exc,HTTPError):
                exc.close()
            if isinstance(exc,ValueError) and str(exc).startswith("publisher policy"):
                blocked=str(exc).endswith(("restricted","_401","_403"))
                delay=max(86400 if blocked else 3600,getattr(policy,"publisher_delay",0))
                state["error"]="denied" if blocked else "throttled" if str(exc).endswith("_429") else "network"
                state["next_retry"]=(datetime.now(timezone.utc)+timedelta(seconds=delay)).isoformat(timespec="seconds")
                paused=True
            return None
    return check


def lookup(group, source, *, deadline=None, approve=None):
    """Only exact public identifiers. Return a transient abstract and item-level rights."""
    def get(url, params):
        req = Request(url+("?"+urlencode(params) if params else ""), headers={
            "User-Agent":"PaperFathom/1 (+https://github.com/lijy115/PaperFathom)"})
        with urlopen(req,timeout=16) as response:
            return json.loads(response.read(6_000_000))
    if source == "datacite":
        single=len(group)==1 and re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}",group[0])
        if single:
            # A small identified lookup needs no search, facets or deep paging.
            identifier="10.48550/arxiv."+group[0]
            try:
                item=get("https://api.datacite.org/dois/"+identifier,{})["data"]
            except HTTPError as exc:
                if exc.code!=404:
                    raise
                exc.close()
                return
            if (not isinstance(item,dict) or item.get("type")!="dois" or str(item.get("id")).lower()!=identifier
                    or not isinstance(item.get("attributes"),dict)
                    or str(item["attributes"].get("doi")).lower()!=identifier):
                raise ValueError("mismatched DOI")
            results=[item]
        else:
            results=get("https://api.datacite.org/dois", {"disable-facets":"true",
                "query":" OR ".join('doi:"10.48550/arxiv.'+k+'"' for k in group),"page[size]":len(group)})["data"]
        for item in results:
            x = item["attributes"]
            abstract = next((v["description"] for v in x["descriptions"]
                             if v["descriptionType"]=="Abstract"),None)
            yield (item["id"].lower().removeprefix("10.48550/arxiv."), x["titles"][0]["title"],
                   clean(abstract), open_by(v.get("rightsUri") for v in x["rightsList"]), x.get("version"))
    elif source == "epmc":
        data = get("https://www.ebi.ac.uk/europepmc/webservices/rest/search", {
            "query":" OR ".join('DOI:"'+k+'"' for k in group),"resultType":"core",
            "format":"json","pageSize":len(group)*2})
        order={key:i for i,key in enumerate(group)}
        # The service may reorder the results. Finish metadata-only matches first,
        # then honor the saved order for the slower article permission requests.
        ordered=sorted(data["resultList"]["result"],key=lambda x:(
            x.get("license")=="cc by",order.get((x.get("doi") or "").lower(),len(order))))
        for x in ordered:
            key=(x.get("doi") or "").lower()
            if key not in order or x.get("isRetracted")=="Y":
                continue
            # A feed-level license label alone is not a rights decision for an article.
            granted=None
            if (key in group and x.get("license")=="cc by" and re.fullmatch(r"PMC[1-9]\d{0,11}",x.get("pmcid") or "")):
                granted=approve(key,x["pmcid"]) if approve else pmc_front(x["pmcid"],key,deadline=deadline)
            yield (key,x.get("title"),plaintext(x.get("abstractText")),granted,None)
    else:
        data = get("https://api.crossref.org/works",{
            "filter":",".join("doi:"+k for k in group),"rows":len(group),"select":"DOI,title,abstract,license"})
        today = date.today().isoformat()
        for x in data["message"]["items"]:
            links = [v.get("URL") for v in x.get("license",[]) if v.get("content-version") in
                     ("vor","unspecified") and v.get("start",{}).get("date-time","9999")[:10]<=today]
            yield (x["DOI"].lower(),(x.get("title") or [""])[0],plaintext(x.get("abstract")),open_by(links),None)



def contains_contact(text):
    """Recognize isolated PCK and mAP thresholds without changing the original text."""
    scan=re.sub(r"(?<![\w.+@-])(?:PCK|mAP)@0\.[0-9]{1,4}(?![\w@-]|\.[\w-])","",text)
    return bool(re.search(r"[\w.+-]+@[\w.-]+\.\w+",scan))


# Only proceedings for which the final submission instructions require the PMLR
# publication agreement. No inference from the host, a free PDF or the series name.
PMLR_VOLUMES = {
    "v267": ("pmlr", "ICML 2025", "International Conference on Machine Learning"),
    "v306": ("icml26", "ICML 2026", "International Conference on Machine Learning"),
    "v301": ("midl25", "MIDL 2025", "The 8th International Conference on Medical Imaging with Deep Learning"),
    "v315": ("midl26", "MIDL 2026", "Medical Imaging with Deep Learning"),
    "v305": ("corl25", "CoRL 2025", "Conference on Robot Learning"),
    "v324": ("corl26", "CoRL 2026", "Conference on Robot Learning"),
    "v258": ("aistats25", "AISTATS 2025", "International Conference on Artificial Intelligence and Statistics"),
    "v300": ("aistats26", "AISTATS 2026", "International Conference on Artificial Intelligence and Statistics"),
    "v286": ("uai25", "UAI 2025", "Conference on Uncertainty in Artificial Intelligence"),
    "v337": ("uai26", "UAI 2026", "Conference on Uncertainty in Artificial Intelligence"),
}
PMLR_AGREEMENT = "6dcc4b8627fbf806ccc1ad8defaffe3fb9e1b190c6c7a903c8710e033feabff3"


def pmlr_volume(row):
    """Check the official directory, edition, venue and permanent publication URL together."""
    from .quality import formal
    if (row.get("kind")!="paper" or row.get("status")!="published" or row.get("publication")!="conference"
            or not isinstance(row.get("authors"),list) or not row["authors"] or not row.get("title") or not formal(row)
            or row.get("level",0)<2
            or row.get("alerts") or row.get("publisher_rule") or row.get("version") or row.get("doi")
            or row.get("arxiv_id") or row.get("proceedings")!="https://proceedings.mlr.press"):
        return
    match=re.fullmatch(r"https://proceedings\.mlr\.press/(v\d+)/[a-z][a-z0-9-]*\.html",row.get("url") or "")
    if match and match[1] in PMLR_VOLUMES:
        source,venue,_=PMLR_VOLUMES[match[1]]
        if (source in row.get("sources",()) and row.get("venue")==venue and row.get("venue_code")==venue.split()[0]
                and (row.get("date") or "")[:4]==venue[-4:]):
            return match[1]


def pmlr_abstract(row,page):
    """Accept one byline-matched publisher abstract, never a PDF, attachment or portal summary."""
    from .pipeline import inspect_text
    volume=pmlr_volume(row)
    if (not volume or "</html>" not in page or "\ufffd" in page or
            re.search(r"(?i)withdrawn|retracted|retraction notice|noai|nosnippet|noindex|noarchive|"
                      r"all rights reserved|creativecommons\.org|(?:rel|name)=['\"]license|"
                      r"\bcc[\s-]+by\b|(?:may not|no) (?:be )?reproduc",page)):
        return
    pairs=re.findall(r'<meta name="citation_([^"]+)" content="([^"]*)"',page)
    def values(key):
        return [clean(html.unescape(v)) for k,v in pairs if k==key]
    # The eighth MIDL proceedings were published in the following calendar year.
    year="2026" if volume=="v301" else row["venue"][-4:]
    dates=values("publication_date")
    if (values("publisher")!=["PMLR"] or values("abstract_html_url")!=[row["url"]]
            or values("conference_title")!=[PMLR_VOLUMES[volume][2]]
            or len(dates)!=1 or not re.fullmatch(year+r"/\d\d/\d\d",dates[0] or "")
            or values("title")!=[clean(row["title"])] or values("author")!=[clean(x) for x in row["authors"]]
            or any(not x for x in values("author"))):
        return
    parts=re.findall(r'<div id="abstract" class="abstract">(.*?)</div>',page,re.S)
    if len(parts)!=1:
        return
    # Preserve literal decimal inequalities across tag stripping and entity decoding.
    part=re.sub(r"<(?=0\.[0-9]{1,8}(?![\w-]))","&lt;",parts[0])
    if re.search(r"<(?!/?(?:i|em|strong|b|sub|sup|p|br)\s*/?>)[!/\w]",part,re.I):
        return
    body=plaintext(part)
    if not body or not 100<=len(body)<=7000 or contains_contact(body):
        return
    try:
        inspect_text(body)
    except ValueError:
        return
    return body


def pmlr_materials(rows,checks,health,limit,*,reader=None,sleep=time.sleep,seconds=215):
    """Bound the public metadata pass and preserve per-host backoff on a new runner."""
    from .bulletin import robot_rules,read_public
    if limit<=0 or material_blocked(checks,"pmlr"):
        return
    if any(material_blocked({"pmlr":health.get(k,{})},"pmlr") for k,_,_ in PMLR_VOLUMES.values()
           if health.get(k,{}).get("errors")):
        return
    available=sorted((r for r in rows if pmlr_volume(r)),key=lambda r:r["id"])
    queue=[r for r in rotate_material(available,checks,"pmlr",len(available)) if not r.get("_licensed")
           and r.get("ai_state")!="edited" and not r.get("ai",{}).get("abstract_zh")
           and (not r.get("material",{}).get("license") or r["material"].get("source")=="pmlr")]
    if not queue:
        return
    read=reader or read_public
    end=time.monotonic()+seconds
    previous=checks.get("pmlr",{}).get("last_id")
    policy,problem=robot_rules("proceedings.mlr.press",read)
    state=material_batch(checks,"pmlr",0)
    if previous:
        state["last_id"]=previous
    def hold(reason,delay):
        state.update(error=reason,errors=state["errors"]+1,
                     next_retry=(datetime.now(timezone.utc)+timedelta(seconds=delay)).isoformat(timespec="seconds"))
    if problem:
        if problem.startswith("robots_http_"):
            state["http"]=int(problem.rsplit("_",1)[-1])
        code=state.get("http")
        reason={429:"throttled",401:"denied",403:"denied"}.get(code,"upstream" if code else "network")
        hold(reason,max(getattr(policy,"publisher_delay",0),86400 if reason=="denied" else 3600))
        return
    rate=policy.request_rate("PaperFathom")
    wait=max(3,policy.crawl_delay("PaperFathom") or 0,rate.seconds/max(1,rate.requests) if rate else 0)
    agreement="https://proceedings.mlr.press/pmlr-license-agreement.html"
    for row in [None]+queue[:min(60,limit)]:
        url=row["url"] if row else agreement
        if not policy.can_fetch("PaperFathom",url):
            hold("denied",86400)
            break
        if time.monotonic()+wait+7>end:
            state["error"]="budget"
            break
        sleep(wait)
        if row:
            state["requested"]+=1
        try:
            page=read(url,240000)
            if row is None:
                if hashlib.sha256(page.encode()).hexdigest()!=PMLR_AGREEMENT:
                    hold("configuration",86400)
                    break
                continue
            body=pmlr_abstract(row,page)
        except (OSError,ValueError,HTTPException) as exc:
            stop=material_failure(state,exc)
            if isinstance(exc,HTTPError):
                exc.close()
            if row is None or stop or state["errors"]>=3:
                if not state.get("next_retry"):
                    state["next_retry"]=(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat(timespec="seconds")
                break
            state["last_id"]=row["id"]
            continue
        state["last_id"]=row["id"]
        if not body:
            continue
        row["_licensed"]=body
        if row.get("evidence") not in ("E2","E3","E4"):
            row["evidence"]="E1"
        row["material"]=dict(source="pmlr",checked=date.today().isoformat(),found=True,
            title=hashlib.sha256(row["title"].encode()).hexdigest(),version=row.get("version"),
            fingerprint=hashlib.sha256(body.encode()).hexdigest(),license="CC BY 4.0")
        state["matched"]+=1
    if len(queue)==state["requested"] and not state["matched"] and not state.get("next_retry"):
        state["next_retry"]=(datetime.now(timezone.utc)+timedelta(hours=24)).isoformat(timespec="seconds")


def acl_origin(r):
    """Require one ACL-owned proceedings identifier without conflicting DOI and URL hints."""
    code=r"202\d\.(?:acl-long|aacl-long|naacl-long|emnlp-main)\.[1-9]\d*"
    page=re.fullmatch(r"https://aclanthology\.org/("+code+r")/",r.get("url") or "")
    doi=(r.get("doi") or "").lower()
    deposit=re.fullmatch(r"10\.18653/(?:v1/)?("+code+r")",doi)
    if re.match(r"https?://aclanthology\.org/",r.get("url") or "",re.I) and not page:
        return None
    if doi and (not deposit or (page and page[1]!=deposit[1])):
        return None
    if page or deposit:
        return "https://aclanthology.org/"+(page or deposit)[1]+"/"
    return None


def acl_records(raw,collection,track):
    """Use the Anthology's official XML. Third-party proceedings do not share the ACL grant."""
    if (len(raw)>12000000 or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw or b"\0" in raw
            or not re.fullmatch(r"202\d\.(?:acl|aacl|naacl|emnlp)",collection)):
        raise ValueError("unsupported anthology metadata")
    root=ET.fromstring(raw.decode("utf-8"))
    year,venue=collection.split(".")
    volumes=[v for v in root.findall("volume") if v.get("id")==track]
    if (root.tag!="collection" or root.get("id")!=collection or len(volumes)!=1 or
            track!=("main" if venue=="emnlp" else "long") or volumes[0].get("type")!="proceedings"):
        raise ValueError("unexpected anthology volume")
    prefix=collection+"-"+track
    volume=volumes[0]
    expected={"publisher":"Association for Computational Linguistics","year":year,"venue":venue}
    identifiers=[n.text for n in volume.findall("meta/doi")]
    if len(identifiers)!=1 or identifiers[0] not in ("10.18653/v1/"+prefix,"10.18653/"+prefix):
        raise ValueError("unverified proceedings DOI")
    if any([n.text for n in volume.findall("meta/"+key)]!=[value] for key,value in expected.items()):
        raise ValueError("unverified proceedings rights")
    records={}
    for paper in volume.findall("paper"):
        code=prefix+"."+paper.get("id","")
        if code in records:
            raise ValueError("duplicate paper identifier")
        records[code]=paper
    return identifiers[0],records


def acl_abstract(r,volume,paper):
    """Bind public metadata to the exact article and byline before using the CC BY abstract."""
    from .pipeline import inspect_text
    page=acl_origin(r)
    if paper is None or not page:
        return
    code=page.split("/")[3]
    doi=volume+"."+paper.get("id","")
    if (doi.rsplit("/",1)[-1]!=code or (r.get("doi") and r["doi"].lower()!=doi)
            or [n.text for n in paper.findall("doi")]!=[doi]
            or len(paper.findall("abstract"))!=1 or len(paper.findall("title"))!=1
            or any(t.tag in ("withdrawal","retraction","license","revision","erratum","withdrawn") for t in paper)
            or set(paper.attrib)!={"id"} or not r.get("authors")):
        return
    title=material_title("".join(paper.find("title").itertext()))
    names=[material_title((a.findtext("first") or "")+" "+(a.findtext("last") or "")) for a in paper.findall("author")]
    if (not title or title!=material_title(r["title"]) or not all(names)
            or names!=[material_title(a) for a in r["authors"]]):
        return
    text=clean("".join(paper.find("abstract").itertext()))
    if not text or not 100<=len(text)<=7000 or contains_contact(text):
        return
    try:
        inspect_text(text)
    except ValueError:
        return
    return text


def acl_materials(rows, checks=None):
    """Check a single ACL metadata file per pass, without downloading any paper or attachment."""
    from .bulletin import Direct
    from .quality import formal
    from urllib.request import build_opener
    checks=checks if checks is not None else {}
    todo=[r for r in rows if r.get("kind")=="paper" and r.get("authors") and formal(r)
          and not r.get("alerts") and not r.get("publisher_rule") and r.get("level",0)>=2
          and r.get("status") not in ("notice","retracted","withdrawn") and acl_origin(r)]
    def key(r):
        return acl_origin(r).split("/")[3].rsplit(".",1)[0]
    todo.sort(key=lambda r:(key(r),r["id"]))
    # Keep a completed record in the cursor order even after its brief becomes available.
    batch=[r for r in rotate_material(todo,checks,"acl",len(todo)) if not r.get("_licensed")
           and not r.get("ai",{}).get("abstract_zh") and r.get("ai_state")!="edited"
           and (not r.get("material",{}).get("license") or r["material"].get("source")=="acl")][:60]
    if not batch:
        return
    prefix=key(batch[0])
    collection,track=prefix.split("-")
    batch=[r for r in batch if key(r)==prefix]
    state=material_batch(checks,"acl",len(batch))
    state["last_id"]=batch[-1]["id"]
    url="https://api.github.com/repos/acl-org/acl-anthology/contents/data/xml/"+collection+".xml?ref=master"
    req=Request(url,headers={"User-Agent":"PaperFathom/2.6 (+https://lijy115.github.io/PaperFathom/)",
                             "Accept":"application/vnd.github.raw+json","Accept-Encoding":"identity"})
    try:
        with build_opener(Direct).open(req,timeout=30) as resp:
            if resp.status!=200 or resp.geturl()!=url:
                raise ValueError("unexpected anthology response")
            volume,records=acl_records(decode_body(resp.read(12000001)),collection,track)
    except (ValueError,OSError,HTTPException,ET.ParseError) as exc:
        material_failure(state,exc)
        if isinstance(exc,HTTPError):
            exc.close()
        return
    for r in batch:
        code=acl_origin(r).split("/")[3]
        body=acl_abstract(r,volume,records.get(code))
        if not body:
            continue
        r["_licensed"]=body
        if r.get("evidence") not in ("E2","E3","E4"):
            r["evidence"]="E1"
        r["material"]=dict(source="acl",checked=date.today().isoformat(),found=True,
                           title=hashlib.sha256(r["title"].encode()).hexdigest(),version=r.get("version"),
                           fingerprint=hashlib.sha256(body.encode()).hexdigest(),license="CC BY 4.0")
        state["matched"]+=1


def arxiv_materials(rows, checks=None):
    """Recheck the exact HTML version for prior version-bound CC BY receipts."""
    from . import deep
    import hashlib
    todo=[r for r in rows if r.get("arxiv_id") and r.get("authors") and r.get("version")
          and r.get("material",{}).get("source")=="arxiv" and r["material"].get("license")=="CC BY 4.0"
          and r.get("ai",{}).get("basis")=="title" and not r.get("alerts")
          and r.get("status") not in ("notice","retracted","withdrawn")]
    checks=checks if checks is not None else {}
    state=None
    for r in rotate_material(todo,checks,"arxiv",6):
        time.sleep(3.5)
        state=material_batch(checks,"arxiv",1,state)
        if r.get("id"):
            state["last_id"]=r["id"]
        try:
            url=deep.url(r)
            req=Request(url,headers={"User-Agent":"PaperFathom/1 (+https://github.com/lijy115/PaperFathom)"})
            with urlopen(req,timeout=25) as resp:
                if resp.geturl()!=url:
                    continue
                page=decode_body(resp.read(12000001)).decode()
            title=re.search(r"<title>(.*?)</title>",page,re.S)
            norm=lambda t:re.sub(r"[\W_]","",t.lower())
            section=re.search(r'class="ltx_abstract"[^>]*>(.*?)</div>',page,re.S)
            if (not title or norm(deep.clean(title[1]))!=norm(r["title"]) or not section
                    or "arXiv:"+deep.identity(r) not in page
                    or not re.search(r"License:\s+CC BY 4\.0\s*</a>",page.split("<article",1)[0])):
                continue
            body=re.sub(r"^Abstract\s*","",deep.clean(section[1]))
            if (100<=len(body)<=7000 and hashlib.sha256(body.encode()).hexdigest()==r["material"]["fingerprint"]
                    and not contains_contact(body)):
                r["_licensed"]=body
                state["matched"]+=1
        except (ValueError,OSError,HTTPException) as exc:
            if material_failure(state,exc):
                break


def material_title(text):
    """Compare title text without paired inline typesetting, keeping all words and exponents."""
    value=html.unescape(text or "")
    value=re.sub(r"<(i|b|em|strong|sup|sub)>([^<>]+)</\1>",r"\2",value,flags=re.I)
    return re.sub(r"[\W_]","",value.casefold())


def revised_material(row):
    """Identify a reviewed preprint family with an authorized replacement edition."""
    import hashlib
    version=row.get("version") or ""
    prior=row.get("versions",{})
    material=row.get("material",{})
    return (row.get("kind")=="paper" and bool(row.get("arxiv_id")) and bool(row.get("authors"))
            and row.get("quality",{}).get("state")=="REVIEW" and not row.get("alerts")
            and row.get("status") not in ("notice","withdrawn","retracted") and not row.get("publisher_rule")
            and row.get("ai_state") not in ("needs_review","blocked","edited")
            and bool(re.fullmatch(r"v[1-9]\d{0,3}",version)) and version in prior
            and any(re.fullmatch(r"v[1-9]\d{0,3}",v) and int(v[1:])<int(version[1:]) for v in prior)
            and material.get("source")=="datacite" and material.get("license")=="CC BY 4.0"
            and material.get("version")==version and material.get("found") is True
            and material.get("title")==hashlib.sha256(row["title"].encode()).hexdigest()
            and bool(re.fullmatch(r"[a-f0-9]{64}",material.get("fingerprint") or ""))
            and row.get("ai",{}).get("basis")!="abstract")


def recover_material(rows, seconds=230, fetch=lookup, sleep=time.sleep, checks=None, health=None, daily=False):
    """Keep protected text out of exports. Store only attribution and checksums in public rows."""
    import hashlib
    from .pipeline import inspect_text
    from .quality import formal
    checks=checks if checks is not None else {}
    # Independent hosts share a wall-clock deadline, never parallel calls to the same host.
    if seconds>55 and fetch is lookup:
        from concurrent.futures import ThreadPoolExecutor
        groups = [[r for r in rows if bool(r.get("arxiv_id"))==arxiv] for arxiv in (True,False)]
        if all(groups):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(recover_material,items,seconds,fetch,sleep,checks,health,daily) for items in groups]
                for future in futures:
                    future.result()
            return
    begin = time.monotonic()
    today = date.today()
    pending, found, permits = {}, {}, set()
    for r in rows:
        if r["kind"]!="paper":
            continue
        r.pop("_licensed",None)
        if r.get("alerts") or r.get("status") in ("notice","retracted","withdrawn") or r.get("publisher_rule"):
            continue
        old = r.get("material",{})
        if old.get("version")==r.get("version") and old.get("title")==hashlib.sha256(r["title"].encode()).hexdigest():
            if old.get("license") and r.get("ai",{}).get("abstract_zh") and (
                    not r.get("abstract") or hashlib.sha256(r["abstract"].encode()).hexdigest()==old.get("fingerprint")):
                continue
            if (old.get("found") or old.get("source")=="unavailable") and not old.get("license") and old.get("checked","")>(today-timedelta(days=14 if old.get("found") and not (r.get("level",0)>=2 and r.get("ai",{}).get("basis")=="title") else 2)).isoformat():
                continue
            if old.get("source") in ("acl","arxiv","pmlr") and old.get("license"):
                continue
        k = (r.get("arxiv_id") or r.get("doi") or "").lower()
        if k and re.fullmatch(r"[\w./();:+-]+",k):
            pending[k] = r
    errors = 0
    checked = set()
    rights_checked = set()
    deferred=set()
    for source in ("crossref","datacite","epmc") if seconds<=55 else ("datacite","crossref","epmc"):
        keys = [k for k,r in pending.items() if bool(r.get("arxiv_id"))==(source=="datacite")
                and (source!="epmc" or k not in found or k not in permits)]
        if material_blocked(checks,source,health):
            continue
        # Prioritize admitted work and confirmed grants, then rotate older checks first.
        revisions=set()
        if daily and source=="datacite":
            revisions=set(sorted(k for k in keys if revised_material(pending[k]))[:4])
        def priority(k):
            return k not in revisions,not formal(pending[k]),not pending[k].get("material",{}).get("license")
        keys.sort(key=lambda k:(priority(k),pending[k].get("material",{}).get("checked",""),k))
        approve=article_approver(pending,checks,begin+seconds,deferred) if keys and source=="epmc" and fetch is lookup else None
        previous_host={"epmc":"pmc_fm","datacite":"datacite"}.get(source)
        last=checks.get(previous_host,{}).get("last_id") if previous_host else None
        if last:
            # One unavailable paper must not block its peers on every new runner.
            resume=next((k for k in keys if pending[k].get("id")==last),None)
            if resume:
                peers=[k for k in keys if priority(k)==priority(resume)]
                i=peers.index(resume)+1
                begin_group=keys.index(peers[0])
                keys[begin_group:begin_group+len(peers)]=peers[i:]+peers[:i]
        state=None
        size = 8 if source=="datacite" else 16
        if source=="datacite":
            # Switch only after the shared retry deadline. Use serial exact requests for one
            # recovery pass after a search failure and for small revision reviews.
            prior=checks.get("datacite",{})
            if (revisions or prior.get("http",0)>=500 or prior.get("error")=="timeout"):
                size=1
        if seconds<=55 and source=="crossref":
            keys=[k for k in keys if pending[k].get("material",{}).get("license")]
        deadline = seconds * .66 if source=="crossref" and seconds>55 else seconds
        for i in range(0,len(keys),size):
            if time.monotonic()-begin>deadline:
                break
            sleep(1.05 if source=="crossref" or size==1 else .65)
            if time.monotonic()-begin>deadline:
                break
            batch = keys[i:i+size]
            state=material_batch(checks,source,len(batch),state)
            if source=="datacite":
                uid=pending[batch[-1]].get("id")
                if uid and re.fullmatch(r"paper-[a-f0-9]{24}",uid):
                    state["last_id"]=uid
            try:
                answers=fetch(batch,source,deadline=begin+deadline,approve=approve) if fetch is lookup else fetch(batch,source)
                for key,title,abstract,allowed,version in answers:
                    label=material_title(title)
                    if key not in batch or not label or label!=material_title(pending[key]["title"]):
                        continue
                    r = pending[key]
                    if source=="datacite" and r.get("version") and not version:
                        continue
                    if version and r.get("version") and str(version).lstrip("v")!=r["version"].lstrip("v"):
                        continue
                    state["matched"]+=1
                    if allowed is not None:
                        rights_checked.add((key,source))
                    if abstract and len(abstract)>70 and (allowed or key not in found):
                        found[key] = (source,abstract)
                        # Never transfer a permission from an empty response to another provider's text.
                        if allowed:
                            permits.add(key)
                if source=='epmc':
                    checked.update(batch)
            except (OSError,ValueError,TypeError,KeyError,IndexError,HTTPException,ET.ParseError,BudgetError) as exc:
                errors += 1
                if isinstance(exc,HTTPError):
                    exc.close()
                if material_failure(state,exc):
                    break
    for key,r in pending.items():
        if key in deferred and key not in permits:
            # Do not turn a failed verification into a multi-day negative cache hit.
            continue
        src,body = found.get(key,(None,None))
        if not body and r.get("ai",{}).get("abstract_zh"):
            continue
        if not body and r.get("abstract") and len(r["abstract"])>70:
            src,body = "catalog",r["abstract"]
        if not body and key not in checked and not r.get("abstract"):
            continue
        if not body and r.get("material",{}).get("found"):
            continue
        old=r.get("material",{})
        if (key not in permits and (key,old.get("source")) not in rights_checked and old.get("license")=="CC BY 4.0"
                and old.get("version")==r.get("version") and old.get("title")==hashlib.sha256(r["title"].encode()).hexdigest()):
            # A fallback abstract does not give us a new rights decision.
            # Preserve the old receipt, but never send fresh material on a failed rights check.
            r.pop("_licensed",None)
            continue
        allow = bool(body and key in permits and r.get("authors") and len(body)<=7000)
        if not allow and r.get("ai",{}).get("abstract_zh") and r.get("material",{}).get("found"):
            continue
        if allow:
            try:
                inspect_text(body)
                if contains_contact(body):
                    raise ValueError
                r["_licensed"] = body
            except ValueError:
                allow = False
        r["material"] = dict(source=src or "unavailable",found=bool(body),checked=today.isoformat(),
                             title=hashlib.sha256(r["title"].encode()).hexdigest(),version=r.get("version"),
                             fingerprint=hashlib.sha256(body.encode()).hexdigest() if body else None,
                             license="CC BY 4.0" if allow else None)
        if body and r.get("evidence") not in ("E2","E3","E4"):
            r["evidence"]="E1"
    print("Material checks",len(pending),"matched",len(found),"licensed",
          sum(bool(x.get("_licensed")) for x in rows),"source exceptions",errors)


PROCEEDINGS = {
    "cvf":"https://openaccess.thecvf.com/CVPR2026?day=all",
    "openreview":"https://api2.openreview.net/notes?content.venueid=ICLR.cc%2F2026%2FConference&limit=50",
    "pmlr":"https://proceedings.mlr.press/v267/",
    "acl":"https://aclanthology.org/volumes/2025.acl-long/",
    "dblp":"https://dblp.org/search/publ/api?q=visual%20token%20compression&format=json&h=30"
}


def proceedings(name,body):
    """Return titles only for cross-checking. A matching title alone cannot prove acceptance."""
    if name=="dblp":
        values=[x["info"]["title"] for x in json.loads(body)["result"]["hits"].get("hit",[])]
    elif name=="openreview":
        values=[x["content"]["title"]["value"] for x in json.loads(body)["notes"]]
    else:
        pattern={
            "cvf":r'<dt\s+class=["\x27]?ptitle[^>]*>\s*<a[^>]+>(.*?)</a>',
            "pmlr":r'<p class="title">(.*?)</p>',
            "acl":r'<strong><a [^>]*href=["\x27]?/20\d\d\.[\w-]+\.[1-9]\d*/[^>]*>(.*?)</a>'
        }[name]
        values=re.findall(pattern,body,re.I|re.S)
    entries=[plaintext(x) for x in values if x]
    if not entries:
        raise ValueError("empty directory")
    return entries


def probe():
    from concurrent.futures import ThreadPoolExecutor
    from .classifier import classify,load_rules
    rules=load_rules()
    def scan(name):
        try:
            req=Request(PROCEEDINGS[name],headers={"User-Agent":"PaperFathom/1.2 (+https://github.com/lijy115/PaperFathom)"})
            with urlopen(req,timeout=24) as response:
                titles=proceedings(name,response.read(12000000).decode())
            hits=[t for t in titles if (classify({"title":t},rules) or {}).get("queries")]
            print("Directory",name,len(titles),"title candidates",len(hits))
        except (OSError,ValueError,TypeError,KeyError,HTTPException) as exc:
            print("Unavailable",name,type(exc).__name__,getattr(exc,"code",0))
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(scan,PROCEEDINGS))


def abstract_index(rows, previous=None):
    """Verify existence and identity without retaining or publishing the lexical index."""
    from .classifier import normalized
    now=datetime.now(timezone.utc)
    if previous and previous.get("next_retry") and now<datetime.fromisoformat(previous["next_retry"]):
        return previous
    pending={r["doi"].lower():r for r in rows if r.get("doi") and not r.get("abstract") and not r.get("index_hash")
             and re.fullmatch(r"10\.\d{4,9}/[\w./()+:-]+",r["doi"])}
    if not pending:
        return previous
    state=dict(checked_at=now.isoformat(timespec="seconds"),requests=0,planned=len(pending),inspected=0,state="ok")
    for start in range(0,min(40,len(pending)),10):
        if start:
            time.sleep(1.5)
        ids=list(pending)[start:start+10]
        params={"filter":"doi:"+"|".join(ids),"per_page":len(ids),"select":"doi,title,abstract_inverted_index"}
        req=Request("https://api.openalex.org/works?"+urlencode(params),headers={
            "User-Agent":"PaperFathom/1.2 (+https://github.com/lijy115/PaperFathom)"})
        try:
            state["requests"]+=1
            with urlopen(req,timeout=16) as response:
                payload=json.loads(response.read(2000000))
                if not isinstance(payload.get("results"),list):
                    raise ValueError("index response")
                for result in payload["results"]:
                    key=result["doi"].lower().removeprefix("https://doi.org/")
                    index=result.get("abstract_inverted_index")
                    if (key in ids and normalized(result["title"])==normalized(pending[key]["title"])
                            and isinstance(index,dict) and len(index)>30):
                        pending[key]["index_hash"]=hashlib.sha256(json.dumps(index,sort_keys=True).encode()).hexdigest()
            state["inspected"]+=len(ids)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,HTTPException) as exc:
            pause=900
            reason=category(exc)
            if isinstance(exc,HTTPError):
                state["http"]=exc.code
                minimum=86400 if exc.code in (401,403) else 3600 if exc.code==429 else pause
                pause=max(minimum,retry_seconds((exc.headers or {}).get("Retry-After","")))
                exc.close()
            state.update(state=reason,next_retry=(datetime.now(timezone.utc)+timedelta(seconds=pause)).isoformat(timespec="seconds"))
            print("Supplementary abstract index deferred",reason)
            break
    state["verified"]=sum("index_hash" in r for r in pending.values())
    if state["state"]=="ok" and state["inspected"]<len(pending):
        state["state"]="partial"
    print("Verified abstract indices",state["verified"],"of",len(pending))
    return state


if __name__=="__main__":
    probe()
