"""Static public documents. Only the validated projection enters this module."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from html import escape, unescape
from pathlib import Path
from urllib.parse import urlsplit, urljoin, quote
from xml.etree import ElementTree as ET
import json
import os
import re
from contextlib import contextmanager
import tempfile
import time

from .catalog import identity, digest
from .digest import BASE, feed, ordered_groups
from .pipeline import inspect_file

NAV = {"":"总览","daily":"今日日报","news":"热点新闻","trending":"实时快讯","papers":"学术论文",
       "code":"开源资源","saved":"我的收藏"}
PAPER_TABS = {"latest":("最新","Latest"), "":("发现","Discover"), "preprints":("预印","Preprints"),
              "conferences":("会议","Conferences"), "journals":("期刊","Journals"), "explore":("探索","Explore")}
AUX = {"mail": "邮件订阅", "thanks": "致谢", "feedback": "反馈"}
LABEL = {"events":"事件档案","venues":"顶会顶刊",**NAV, **AUX, "search": "站内搜索", "daily/archive": "历史日报"}
BRAND = "PaperFathom"
REPO = "https://github.com/lijy115/PaperFathom"
ASSETS = ("app.js", "preferences.js", "style.css", "mark.svg", "share.png")
NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
# Reviewed historical identifiers not recoverable from a current external identifier.
REDIRECTS = {}
PAPER = r"paper-[a-f0-9]{24}"
ROUTE = re.compile(r"(?:events/event-[a-f0-9]{24}|trending/event-[a-f0-9]{24}|news/news-[a-f0-9]{24}|papers/"+PAPER+
                   r"|papers/(?:latest|preprints|conferences|journals|explore)|venues/[a-z0-9][a-z0-9-]{0,63}(?:/(?:19|20)\d\d)?|papers/topics/[a-z][a-z0-9-]{1,63}"
                   r"|code/r-[a-f0-9]{24}|daily/\d{4}-\d\d-\d\d|(?:papers|news|code)/page/[1-9]\d*)")
CHUNK = re.compile(r"records/(?:reading|library|wire|search-\d+|(?:unknown|\d{4}-\d{2})-\d+)-[a-f0-9]{16}\.json")


def e(value):
    return escape(str(value), quote=True)


def text(value):
    return re.sub(r"</?(?:scp|sub|sup|i|b)>", "", unescape(value), flags=re.I)


def jsdata(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            .replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e"))


def reader_paper(row):
    """Project a standalone paper reader without duplicating the archival audit trail."""
    card = dict(row)
    if row.get("display_title") == row["title"] and not re.search(r"[<&]", row["title"]):
        card.pop("display_title", None)
    # Historical reviews stay in catalog.json and in the recoverable archive.
    if row.get("quality"):
        card["quality"] = {k: v for k, v in row["quality"].items() if k != "previous"}
        if row.get("assessment"):
            card["assessment"] = {k: v for k, v in row["assessment"].items() if k in ("academic", "rubric")}
    # Only reading permissions and publication links are used on this route.
    if row.get("material"):
        card["material"] = {k: v for k, v in row["material"].items() if k in ("found", "license")}
    if row.get("verification"):
        card["verification"] = {k: v for k, v in row["verification"].items()
                                if k in ("camera", "lncs", "related", "abstract_source")}
    return card


def public_base():
    value = os.environ.get("PAPERFATHOM_SITE", BASE).rstrip("/")+"/"
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9_-]+)*/", value) or ".." in value:
        raise ValueError("invalid public base")
    return value


def external(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or re.search(r'[\x00-\x20\\<>"\x7f]', url)):
        raise ValueError("invalid public URL")
    return url



# Fixed editorial questions are navigation aids, never attributed to an author.
FOCUS=(
    ("vision-foundation","视觉基础模型","Vision Foundation Models","T01","哪些特征能跨任务复用？关注冻结编码器与全量微调的差异。"),
    ("vision-language","视觉语言模型","Vision-Language Models",r"vision[- ]language|image[- ]text|\bvlms?\b","图文对齐如何影响定位和细粒度理解？"),
    ("mllm","多模态大语言模型","Multimodal Large Language Models","T03","比较视觉编码、上下文容量与幻觉控制。"),
    ("world-models","世界模型","World Models","T04","动作条件与多步预测是否支持真实交互？"),
    ("visual-tokens","视觉词元压缩","Visual Token Compression",r"token.{0,25}(?:compress|prun|reduc|merg)|(?:compress|prun).{0,25}token","节省计算量时，小目标与局部细节是否丢失？"),
    ("self-supervised","自监督视觉学习","Self-Supervised Visual Learning","T02","预训练目标对低标注任务有什么影响？"),
    ("medical-3d","三维医学视觉语言模型","3D Medical Vision-Language Models","T08","体数据与报告如何对齐？检查患者级划分和外部验证。"),
    ("medical-segmentation","医学图像分割","Medical Image Segmentation",r"segment","核对边界误差、病灶大小及跨中心泛化。"),
    ("medical-foundation","医学基础模型","Medical Foundation Models","T07","跨设备及不同器官上的迁移是否稳定？"),
    ("earth-foundation","遥感基础模型","Remote Sensing Foundation Models","T10","关注尺度、传感器和地理分布偏移。"),
    ("hyperspectral","高光谱分类","Hyperspectral Image Classification",r"hyperspectral.{0,85}classif|classif.{0,85}hyperspectral","检查空间隔离划分、邻域泄漏及跨场景表现。"),
    ("earth-world","遥感世界模型","Remote Sensing World Models","T12","时空推演能否区分地表变化与观测噪声？"),
)


def focus_match(r,slug,pattern):
    if slug=="medical-segmentation" and "B02" not in r.get("domains",[]):
        return False
    if pattern.startswith("T"):
        return pattern in r.get("topics",[])
    return bool(re.search(pattern,r.get("title",""),re.I))


def edition_year(r):
    # Proceedings often carry a copyright year after the actual meeting.
    if r.get("venue_kind")=="conference":
        years=set(re.findall(r"\b(?:19|20)\d{2}\b",r.get("venue") or ""))
        if len(years)==1:
            return next(iter(years))
        if re.match(r"(19|20)\d\d",r.get("published_at") or ""):
            return r["published_at"][:4]
    for key in ("issue_at","published_at","online_at","date"):
        if re.match(r"(19|20)\d\d",r.get(key) or ""):
            return r[key][:4]
    return ""


def collections(rows):
    from .quality import formal
    data={}
    for row in rows:
        if row["kind"]!="paper" or not formal(row):
            continue
        for slug,zh,en,pattern,question in FOCUS:
            if focus_match(row,slug,pattern):
                data.setdefault("papers/topics/"+slug,dict(zh=zh,en=en,question=question,ids=[]))["ids"].append(row["id"])
        code=row.get("venue_code")
        if code and row.get("status")=="published":
            stem=re.sub("[^a-z0-9]+","-",code.lower()).strip("-")
            if not re.fullmatch("[a-z0-9-]{1,64}",stem):
                continue
            year=edition_year(row)
            for part in (["","/"+year] if year else [""]):
                name=code+part.replace("/"," · ")
                group=data.setdefault("venues/"+stem+part,dict(zh=name,en=name,venue=code,publication=row.get("venue_kind"),ids=[]))
                if group["venue"]!=code:
                    raise ValueError("venue collision")
                group["ids"].append(row["id"])
    return data


def route(key):
    if key not in LABEL and key not in ("home", "404") and not ROUTE.fullmatch(key):
        raise ValueError("unapproved route")
    if key.startswith("daily/") and key != "daily/archive":
        date.fromisoformat(key[6:])
    return key+"/" if key else ""


def a(url, label):
    return f'<a href="{e(url)}">{e(label)}</a>'


def linkout(url, label):
    return a(external(url), label)


def indicator_credit(row):
    if "eurostat" not in row.get("sources",[]):
        return ""
    return ("<small>英文原始公告由欧盟统计局（Eurostat）在 Europa 发布，© European Union "+
            e(row["published_at"][:4])+" · "+linkout("https://creativecommons.org/licenses/by/4.0/","CC BY 4.0")+
            "。PaperFathom 独立编写双语摘要并负责中文表述。欧盟统计局不承担改写责任，原文为准。</small>")


def title(row):
    return row.get("title_zh") or text(row["title"])


def slug(row):
    return ("papers/" if row["kind"] == "paper" else "news/")+row["id"]


def resources(rows):
    found = {}
    for x in rows:
        if x["kind"] != "paper":
            continue
        pairs = [(v["url"], v) for v in x.get("cards", [])]
        if x.get("repository"):
            pairs.append((x["repository"], None))
        for url, card in pairs:
            external(url)
            name = "/".join(url.rstrip("/").split("/")[-2:])
            rid = "r-"+digest(url)
            old = ("hf-"+card["kind"]+"-"+"~".join(quote(p, safe="~!*'()") for p in name.split("/"))
                   if card else "code-"+x["id"])
            item = found.setdefault(url, dict(id=rid, name=name, papers=[], card=card, aliases=[]))
            item["papers"].append(x)
            item["aliases"].append(old)
    if len({r["id"] for r in found.values()}) != len(found):
        raise ValueError("resource collision")
    return found


def aliases(rows, redirects=REDIRECTS):
    keys = {x["id"] for x in rows if x["kind"] == "paper"}
    targets = dict(redirects)
    for x in rows:
        if x["kind"] != "paper":
            continue
        for key in identity(x)[0]:
            alias = "paper-"+digest("paper:"+key)
            if alias != x["id"] and targets.setdefault(alias, x["id"]) != x["id"]:
                raise ValueError("ambiguous paper alias")
    for old, new in targets.items():
        if not re.fullmatch(PAPER, old) or old in keys or new not in keys:
            raise ValueError("unsafe or conflicting paper alias")
    return targets


def sitemap(urls, limit=45000, size=45_000_000):
    """Conservative raw byte and URL caps, also applied to the index."""
    def document(tag, entries):
        return (f'<?xml version="1.0" encoding="UTF-8"?>\n<{tag} xmlns="{NAMESPACE}">\n'.encode()
                + b"".join(entries)+f"</{tag}>\n".encode())
    parts, lines, total = {}, [], 256
    base = public_base()
    def flush():
        name = f"sitemap-{len(parts)+1:03}.xml"
        parts[name] = document("urlset", lines)
    for url, modified in sorted(urls.items()):
        if not url.startswith(base) or not url.endswith("/") or any(t in url for t in "?#"):
            raise ValueError("noncanonical URL")
        when = f"<lastmod>{date.fromisoformat(modified)}</lastmod>" if modified else ""
        row = f"<url><loc>{e(url)}</loc>{when}</url>\n".encode()
        if len(row)+256 > size:
            raise ValueError("oversized sitemap entry")
        if len(lines) >= limit or total+len(row) > size:
            flush()
            lines, total = [], 256
        lines.append(row)
        total += len(row)
    flush()
    if len(parts) == 1:
        return {"sitemap.xml": next(iter(parts.values()))}
    index = document("sitemapindex", [f"<sitemap><loc>{e(base+k)}</loc></sitemap>\n".encode() for k in parts])
    if len(parts)>50000 or len(index)>50_000_000:
        raise ValueError("sitemap index limit")
    return {**parts, "sitemap.xml": index}


def citation(row):
    """Highwire fields refer to the original publication, never to the portal."""
    authors = row.get("authors", [])
    result = {"@type": "ScholarlyArticle", "url": external(row["url"]), "name": text(row["title"])}
    meta = []
    if authors:
        result["author"] = [{"@type": "Person", "name": name} for name in authors]
        meta = [("title", result["name"]), *(("author", name) for name in authors)]
    when = (row.get("published_at") or "")[:10]
    if when and re.fullmatch(r"\d{4}(-\d\d(-\d\d)?)?", when):
        result["datePublished"] = when
        meta.append(("publication_date", when.replace("-", "/")))
    if row.get("doi"):
        result["identifier"] = {"@type": "PropertyValue", "propertyID": "DOI", "value": row["doi"]}
        meta.append(("doi", row["doi"]))
    if row.get("arxiv_id"):
        meta.append(("arxiv_id", row["arxiv_id"]))
    if row.get("venue") and row.get("status")=="published":
        result["isPartOf"] = {"@type": "CreativeWork", "name": row["venue"]}
        if row.get("issn"):
            meta.append(("journal_title", row["venue"]))
    if row.get("pdf") and re.fullmatch(r"https://arxiv\.org/pdf/\d{4}\.\d{4,5}(?:v\d+)?(?:\.pdf)?", row["pdf"]):
        meta.append(("pdf_url", row["pdf"]))
    return result, "".join(f'<meta name="citation_{k}" content="{e(v)}">' for k,v in meta) if authors else ""


def metadata(key, name, description, canonical, entity, index, citation_tags):
    base = public_base()
    description = " ".join(description.split())[:168] or name
    heading = (name if name.startswith(BRAND+" ") else name+"｜"+BRAND) if key else BRAND+"｜计算机视觉、多模态与世界模型论文追踪"
    section = key.split("/")[0]
    og_type = "article" if entity.get("@type") in ("Article","ScholarlyArticle") else "website"
    tags = [f"<title>{e(heading)}</title>", f'<link rel="canonical" href="{e(canonical)}">',
            f'<meta name="description" content="{e(description)}">', citation_tags]
    if not index:
        tags.append('<meta name="robots" content="noindex,follow">')
    for prefix, attr in (("og", "property"), ("twitter", "name")):
        data = dict(title=heading, description=description, image=base+"share.png")
        data.update(dict(site_name=BRAND, type=og_type, url=canonical) if prefix=="og" else dict(card="summary_large_image"))
        tags.extend(f'<meta {attr}="{prefix}:{k}" content="{e(v)}">' for k,v in data.items())
    page = {"@type": "WebPage", "name": name, "url": canonical, "description": description}
    if entity:
        page["mainEntity"] = entity
    graph = [page]
    if not key:
        graph.extend([{"@type":"WebSite","name":BRAND,"url":base},
                      {"@type":"Organization","name":BRAND,"url":base,"logo":base+"mark.svg"}])
    elif section in LABEL:
        trail = [(BRAND, base)]
        if key != section:
            trail.append((LABEL[section], base+route(section)))
        trail.append((name, canonical))
        graph.append({"@type":"BreadcrumbList","itemListElement":[
            {"@type":"ListItem","position":i,"name":label,"item":url}
            for i,(label,url) in enumerate(trail,1)]})
    data = jsdata({"@context":"https://schema.org","@graph":graph})
    tags.append(f'<script type="application/ld+json">{data}</script>')
    return "\n".join(tags)


def fields(items):
    return "<dl>"+"".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k,v in items if v)+"</dl>"


def warning(row):
    return (row.get("alerts") or row.get("event_notice") or row.get("status")=="notice"
            or row.get("action") in ("correction","withdrawal"))


def analysis(x):
    if warning(x):
        return ""
    ai = x.get("editorial") or x.get("ai") or {}
    if not ai:
        return "<p>规则阅读线索 · "+e(x["guide"])+"</p>" if x.get("guide") else ""
    from .notes import LABELS, destination
    extra=""
    if x.get("body_check"):
        b=x["body_check"]
        extra='<p>'+linkout(destination(x),"查看已核验的全文")+' · '+str(b["extent"])+(
            " 节" if b["source"] in ("arxiv","pmc") else " 页")+' · 仅核验正文可读性，未据此评分</p>'
    if x.get("signals"):
        sig=x["signals"]
        kind={"openalex":"摘要索引词","preprint":"关联预印本摘要术语"}.get(sig["source"],"摘要术语")
        credit=e(LABELS[sig["source"]])
        if sig.get("related"):
            credit=linkout("https://arxiv.org/abs/"+sig["related"],credit)
        note=sig.get("note",{})
        lead=('<p>'+e(note["guide"])+'</p><p>'+e(note["question"])+'</p>' if note else "")
        by=("AI 阅读提示 · "+e(note["model"])+" · " if note else "")
        return ('<div class="evidence"><b>'+by+kind+'</b>'+lead+'<p>'+e(" · ".join(sig["terms"]))+
                '</p><small>'+credit+' · '+e(sig["checked"])+' · 术语仅供定位，方法与结论请核对原文。</small></div>'+extra)
    label = "PaperFathom 校订 · 依据摘要" if x.get("editorial") else "AI 导读 · "+("依据摘要" if ai.get("abstract_zh") else "仅依据题名")
    body = f'<div class="evidence"><b>{label}</b><p>{e(ai["one_line"])}</p></div>'
    if ai.get("abstract_zh"):
        body += '<h2>中文摘要</h2><p>'+e(ai["abstract_zh"].replace("\\%","%"))+'</p>'
        article=re.fullmatch(r"https://proceedings\.mlr\.press/v(\d+)/[a-z0-9-]+\.html",x["url"])
        credit=("PMLR "+article[1]+" · "+x["venue"]) if article and x.get("venue") else "原文"
        body += '<small>译自上列作者的摘要，译文有改动。'+linkout(x["url"],credit)+" · "+linkout(
            "https://creativecommons.org/licenses/by/4.0/", "CC BY 4.0")+"</small>"
        keys = {"background":"研究背景","question":"研究问题","method":"核心方法","approach":"方法",
                "contribution":"主要贡献","experiments":"实验设置","findings":"作者报告的发现",
                "scope":"适用范围","limitations":"作者指出的局限","gap":"待核查问题","reason":"阅读理由"}
        body += fields((label,ai.get(k)) for k,label in keys.items())
    return body+extra

class Site:
    def __init__(self, root, dest, catalog):
        self.root, self.dest, self.data = root, dest, catalog
        self.base = public_base()
        self.template = (root/"web/index.html").read_text("utf8")
        # Share the same trusted SVG paths across static and enhanced navigation.
        library=(root/"web/app.js").read_text("utf8").split("const icons={",1)[1].split("\n}",1)[0]
        self.nav_icons=dict(re.findall(r"(\w+):'([MLHVQACZmlhvqacz\d .-]+)'",library))
        for asset in ("style.css","app.js","preferences.js"):
            token = sha256((root/"web"/asset).read_bytes()).hexdigest()[:12]
            self.template = self.template.replace("./"+asset, "./"+asset+"?v="+token)
        # A hash permits this fixed preference script alone. No visitor data goes into it.
        import base64
        prefs=(root/"web/preferences.js").read_text("utf8")
        digest=base64.b64encode(sha256(prefs.encode()).digest()).decode()
        self.fast_template=re.sub(r'<script src="\./preferences\.js\?v=[0-9a-f]+"></script>',
                                  lambda _:f"<script>{prefs}</script>",self.template)
        self.fast_template=self.fast_template.replace("script-src 'self'", f"script-src 'self' 'sha256-{digest}'")
        self.pending, self.rendered = {}, {}
        self.urls, self.files, self.targets = {}, set(), set()
        self.rows = {r["id"]:r for r in catalog["rows"]}
        self.issues = catalog["issues"]
        self.resources = resources(catalog["rows"])
        self.by_paper, self.topics, self.bulletins = defaultdict(list), defaultdict(list), defaultdict(list)
        for url, item in self.resources.items():
            for paper in item["papers"]:
                self.by_paper[paper["id"]].append((url,item))
        ordered = sorted(self.rows.values(), key=lambda x:(x["date"],bool(x.get("focus"))),reverse=True)
        from .quality import formal
        self.venue_index={}
        self.all_papers = [r for r in ordered if r["kind"]=="paper"]
        self.papers = [r for r in self.all_papers if formal(r)]
        self.news = [r for r in ordered if r["kind"]=="news"]
        for x in self.papers:
            for key in x["topics"]:
                self.topics[key].append(x)
        for issue in self.issues:
            for uid in dict.fromkeys(v for keys in issue["groups"].values() for v in keys):
                self.bulletins[uid].append(issue)

    def write(self, name, data):
        if name in self.files or not permitted(name):
            raise ValueError("unapproved or duplicate site output")
        path = self.dest/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.files.add(name)

    def page(self, key, name, description, body, *, entity=None, tags="", modified=None,
             forward=None, context=None, index=True):
        if key in {"","news","trending","papers","code","saved","feedback","mail","thanks","daily","daily/archive",
                   *("papers/"+k for k in PAPER_TABS if k)} and key not in self.rendered:
            self.pending[key] = dict(name=name, description=description, body=body, entity=entity, tags=tags,
                                     modified=modified, forward=forward, context=context, index=index)
            return
        path = route(key)
        prefix = self.base if key=="404" else "../"*path.count("/") or "./"
        index = index and key not in ("saved","search","mail","feedback","404") and forward is None
        canonical = self.base+("404.html" if key=="404" else route(forward if forward is not None else key))
        if index:
            if canonical in self.urls:
                raise ValueError("duplicate canonical")
            self.urls[canonical] = modified
        root = key.split("/")[0]
        active = {"venues":"papers","events":"news","home":""}.get(root,root)
        names={"":"Overview","daily":"Daily Digest","news":"Top Stories","trending":"Live Feed",
               "papers":"Papers","code":"Open Source","saved":"My Library","git":"GitHub",
               "mail":"Subscribe","thanks":"Credits","feedback":"Feedback"}
        def symbol(key):
            return f'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="{self.nav_icons[key]}"/></svg>'
        def nav(items, sidebar=False):
            result=[]
            for k,v in items.items():
                target=REPO if k=="git" else prefix+route("papers/latest" if k=="papers" else k)
                extra=' target="_blank" rel="noopener noreferrer"' if k=="git" else ""
                if sidebar:
                    extra+=f' data-section="{k or "home"}"'
                    if k==active:
                        extra+=' aria-current="page"'
                    detail=symbol("up") if k=="git" else '<span data-nav-unread hidden></span>' if k=="feedback" else ""
                    v=symbol(k or "home")+f'<span class="nav-label"><span>{v}</span><span>{names[k]}</span></span>'+detail
                current = ' class="active"' if k == active else ""
                result.append(f'<a href="{target}"{current}{extra}>{v}</a>')
            return "".join(result)
        logo = f'<a class="brand" href="{prefix}"><img width="34" height="34" src="{prefix}mark.svg" alt="">PaperFathom</a>'
        sidebar = logo+'<nav>'+nav(NAV,True)+'</nav><nav class="bottom">'+nav({"git":"GitHub",**AUX},True)+'</nav>'
        header = '<nav class="plain-nav">'+a(prefix,"PaperFathom")+nav(NAV)+nav(AUX)+a(REPO,"GitHub")+'</nav>'
        header += '<div class="trail">'+a(prefix,"PaperFathom")+(' / '+a(prefix+route(key.split("/")[0]),LABEL[key.split("/")[0]]) if key and key not in ("404","home") else "")+'</div>'
        if forward is not None:
            header += f'<a id="forward" href="{prefix+route(forward)}">打开规范页面</a>'
        rendered = self.rendered.get(key)
        if rendered:
            body = rendered["html"].replace("/__pf__/", "./")
            header = rendered["header"].replace("/__pf__/", prefix)
        if root in ("papers","venues"):
            section=key.removeprefix("papers/")
            selected=section if section in PAPER_TABS else ""
            if root=="venues":
                code=self.venue_index.get(key)
                selected="journals" if code in self.data.get("directory",{}).get("journals",{}) else "conferences"
            if key.startswith("papers/topics/"):
                selected="explore"
            tabs=[]
            for slug,(zh,en) in PAPER_TABS.items():
                tab_path=route("papers/"+slug if slug else "papers")
                state=' class="selected" aria-current="page"' if slug==selected else ""
                tabs.append(f'<a href="./{tab_path}" data-paper-tab="{slug}"{state}>'
                            f'<span class="nav-label"><span>{zh}</span><span>{en}</span></span></a>')
            body='<div class="tabs discovery" data-paper-nav>'+"".join(tabs)+'</div>'+body
        meta = metadata(key,name,description,canonical,entity or {},index,tags)
        payload = f'<script type="application/json" id="reader">{jsdata(context)}</script>' if context else ""
        if rendered:
            packet=rendered["packet"]
            for k in ("top","english"):
                packet[k]=packet[k].replace("/__pf__/", prefix)
            payload = f'<script type="application/json" id="snapshot">{jsdata(packet)}</script>'
        # Expand template tokens once. Untrusted text cannot introduce another template substitution.
        values = {"metadata":meta,"navigation":sidebar,"header":header,"route":key,
                  "article":body.replace('href="./','href="'+prefix),"context":payload}
        html = re.sub(r"<!--(\w+)-->",lambda m:values[m[1]], (self.fast_template if rendered else self.template).replace('="./','="'+prefix))
        if rendered:
            html=html.replace('class="prebuilt" data-route=',f'data-page="{root or "home"}" data-route=',1)
        if key=="feedback" and os.getenv("PF_BOARD_API"):
            origin=os.environ["PF_BOARD_API"]
            sitekey=os.getenv("PF_BOARD_SITEKEY","")
            if not (re.fullmatch(r"https://paperfathom-board\.[a-z0-9-]+\.workers\.dev",origin)
                    and re.fullmatch("[A-Za-z0-9_-]{15,100}",sitekey)):
                raise ValueError("invalid public board configuration")
            html=html.replace("connect-src 'self'", "connect-src 'self' "+origin).replace(
                "script-src 'self'", "script-src 'self' https://challenges.cloudflare.com").replace(
                "frame-src ", "frame-src https://challenges.cloudflare.com ").replace(
                "</head>",f'<meta name="board-api" content="{origin}" data-sitekey="{sitekey}"></head>')
        if len(re.findall(r"<h1(?: |>)",html))!=1 or 'href="#/' in html or not description:
            raise ValueError("incomplete document")
        for href in re.findall(r' (?:href|src)="([^"]*)"',html):
            address = urlsplit(urljoin(self.base+path,unescape(href)))
            if address.scheme!="https":
                raise ValueError("bad link scheme")
            if address.netloc==urlsplit(self.base).netloc:
                rootpath = urlsplit(self.base).path
                if not address.path.startswith(rootpath):
                    raise ValueError("link outside project")
                rel = address.path[len(rootpath):]
                self.targets.add(rel+("index.html" if not rel or rel.endswith("/") else ""))
        self.write("404.html" if key=="404" else path+"index.html",html.encode())

    def item(self, x):
        return a("./"+route(slug(x)),title(x))

    def tags(self, x):
        labels = {**self.data["axes"]["A"],**self.data["axes"]["B"]}
        return " · ".join(labels.get(k,k) for k in x["directions"]+x["domains"])

    def listing(self, rows):
        return "".join('<article class="mini"><small>'+e(x["date"])+" · "+e(self.tags(x))+
                       '</small><h3>'+self.item(x)+'</h3><p>'+e("更正或撤回提示" if warning(x) else
                       x.get("brief") or ", ".join(x.get("authors",[])[:3]))+'</p></article>' for x in rows)

    def document(self, x, position=None):
        p, uid = x["kind"]=="paper", x["id"]
        refs = [z["id"] for z in x.get("links",[]) if z["id"] in self.rows and z.get("by")!="mention"]
        refs.extend(x.get("reports",[]))
        name, original = title(x), text(x.get("display_title") or x["title"])
        desc = x.get("brief") or original
        by = " · ".join(self.data["sources"].get(k,k) for k in x["sources"])
        body = f'<article class="detail"><small>{e(by)}　{e(x["date"])}</small><h1>{e(name)}</h1>'
        if warning(x):
            body += '<p class="alert">更正或撤回提示 · 请先核查原始来源。</p>'
            desc = "更正或撤回提示 · "+original
        if x.get("publisher_rule"):
            body+='<p class="alert">'+e(x["reason"])+'</p>'
        if x.get("quartiles"):
            ranks=" / ".join(x["quartiles"])
            body+='<p>JCR 2026 · JIF 2025 · '+e(ranks)+'</p>'
        if name != original:
            body += f'<h2>{e(original)}</h2>'
        if x.get("authors"):
            body += '<p>'+e(", ".join(x["authors"]))+'</p>'
        body += '<p class="guide">'+e(self.tags(x))+'</p><div class="actions">'+linkout(x["url"],"原文")
        if x.get("pdf"):
            body += linkout(x["pdf"],"PDF")
        for url,r in self.by_paper[uid]:
            body += a("./code/"+r["id"]+"/",r["name"])+linkout(url,"访问资源")
        body += "</div>"+analysis(x)
        tags = ""
        if p:
            if x.get("connections"):
                labels={"cites":"引用","cited_by":"被引","authors":"作者同名","institutions":"同名机构"}
                body+='<h2>研究线索</h2><p>引用依据 Crossref 登记的 DOI。作者和机构同名仅供查找。</p>'
                for ref,hints in sorted(x["connections"].items()):
                    body+='<p>'+e(" · ".join(labels[k] for k in hints))+" "+a("./papers/"+ref+"/",ref)+"</p>"
            entity,tags = citation(dict(x,title=original))
            if q:=x.get("quality"):
                if x["level"]<2 and not warning(x):
                    body += '<p class="alert">'+e(x["reason"])+'</p>'
                body += '<h2>阅读判断</h2>'+fields([("推荐等级","L"+str(x["level"])),("研究相关度","高度相关" if q["R"]>=85 else "相关" if q["R"]>=70 else "待核"),
                         ("阅读推荐度","优先" if x["level"]>=3 else "按需"),("七维学术价值",q["Q"]["grade"]),("会议轨道",x.get("track")),
                         ("置信与已知权重",q.get("C","—")+" · "+str(q["coverage"])+"%"),("评阅依据",q["basis"]+" · "+(" + ".join(filter(None,[q.get("model"),q.get("second")])) or "规则初筛")),("复核日期",q["reviewed_at"][:10])])
                if x.get("proceedings"):
                    body+=linkout(x["proceedings"],"会议来源")
                    if x.get("verification",{}).get("camera"):
                        body+="<p>MICCAI 主会 · LNCS "+e(x["verification"]["lncs"])+" · 作者终稿与评审入口 · 摘要与译文使用许可待确认</p>"
                if x.get("verification",{}).get("related"):
                    body+=linkout("https://doi.org/"+x["verification"]["related"],"相关预印本")
            status = {"preprint":"预印本","published":"正式发表","notice":"更正或撤回通知"}
            publication = [("发表状态",status.get(x.get("status"),"待核实")),("机构"," · ".join(x["institutions"])),
                           ("在线发表",x.get("online_at")),("卷期日期",x.get("issue_at")),
                           ("卷",x.get("volume")),("期",x.get("issue")),("PMCID",x.get("pmcid")),
                           ("首次公开",x.get("first_public_at")),("出版 / 发布",x.get("published_at")),
                           ("收录",x["added"]),("实质更新",x.get("changed")),("会刊",x.get("venue")),
                           ("DOI",x.get("doi")),("arXiv",x.get("arxiv_id")),("PMID",x.get("pmid")),
                           ("预印平台",x.get("platform")),("版本",x.get("version")),("版次记录"," · ".join(f"{v} {d}" for v,d in x.get("versions",{}).items())),
                           ("证据等级",x.get("evidence")),("既有五维评价",x.get("grade")),("模型"," · ".join(x.get("models",[]))),
                           ("数据集"," · ".join(x.get("datasets",[])))]
            from .quality import DEPTH
            publication.append(("阅读深度",DEPTH[x.get("quality",{}).get("depth",0)]))
            publication.extend((k," · ".join(v)) for k,v in sorted(x.get("facets",{}).items()))
            body += '<h2 id="record">出版与版次</h2>'+fields(publication)
            if not warning(x):
                body += '<h2 id="evidence">阅读依据</h2><p>'+e(x.get("reason") or x.get("question",""))+'</p>'
                if x.get("deep"):
                    from .deep import url as source, DIMS
                    s=x["deep"]
                    body+='<h2 id="reading">七维精读 · '+e(" / ".join(dict.fromkeys(v["prompt"] for v in s["reviews"])))+'</h2><p>两次独立模型评阅。仅核查主文与表格文字，未核对原图、附录及复现实验。U 表示证据不足或待复核。</p>'
                    body+=linkout(source(x),("Europe PMC " if s.get("doi") else "arXiv ")+s["code"]+" · CC BY 4.0 · 中文评阅")
                    for v in s["reviews"]:
                        body+='<h3>'+e(v["model"])+' · '+e(v["at"][:10])+'</h3><p>'+e(v["gap"])+'</p>'
                        for k,label in DIMS.items():
                            anchor=v["anchors"][k]
                            body+='<p><strong>'+label+' '+str(v["scores"][k])+'/5</strong> '+e(v["reasons"][k])+' '+linkout(source(x)+"#"+anchor["section"],anchor["section"]+" +"+str(anchor["offset"]))+'</p>'
                if x.get("study"):
                    body += '<h2>全文文字评阅</h2><p>模型试评依据正文、表格文字与图注，未核查原图或补充材料。</p>'
                    for review in x.get("qstudy",{}).get("reviews",[]):
                        body += '<h3>七维评阅 · '+e(review["model"])+'</h3>'+fields(review["reasons"].items())
                    for review in x["study"]["reviews"]:
                        body += '<h3>'+e(review["model"])+'</h3>'+fields((k,review["reasons"][k]) for k in "PIEGT")
            year = x["date"][:4]
            bib = ",\n".join(k+" = {"+v.replace("{","").replace("}","")+"}" for k,v in (
                ("title",original),("author"," and ".join(x["authors"])),("year",year),("doi",x.get("doi")),("url",x["url"])) if v)
            ris = ["TY  - GEN","TI  - "+original,*("AU  - "+s for s in x["authors"])]
            if year:
                ris.append("PY  - "+year)
            if x.get("doi"):
                ris.append("DO  - "+x["doi"])
            ris.extend(["UR  - "+x["url"],"ER  - "])
            body += '<details><summary>BibTeX · RIS</summary><pre>'+e("@misc{"+uid+",\n"+bib+"\n}\n\n"+"\n".join(ris))+"</pre></details>"
            if position+1<len(self.papers):
                refs.append(self.papers[position+1]["id"])
            peers = dict.fromkeys(y["id"] for k in x["topics"] for y in self.topics[k][:4] if y!=x)
            refs.extend(list(peers)[:3])
        else:
            entity = {"@type":"Article","headline":original,"url":x["url"]}
            if x.get("published_at"):
                entity["datePublished"] = x["published_at"]
            body += fields([("类别",x.get("category")),("发布时间",x.get("published_at")),
                            ("最近进展",x.get("event_at")),("独立来源链",x.get("chains"))])
            if x.get("eligible"):
                body+="<p>"+e(x["news_level"]+" · "+x["nature"]+" · "+x["brief"])+"</p>"
            elif x.get("news_level")=="E0":
                body+="<p>仅有题名线索，待补查</p>"
            body += indicator_credit(x)+"<h2>事件时间线</h2>"
            for k in x.get("reports",[]):
                r = self.rows[k]
                body += "<p>"+e(r["date"])+" · "+linkout(r["url"],r["title"])+"</p>"
        siblings = [self.rows[k] for k in dict.fromkeys(refs) if k!=uid]
        if siblings:
            body += "<h2>延伸阅读</h2>"+"".join("<p>"+self.item(y)+"</p>" for y in siblings)
        issues = []
        for i in self.bulletins[uid]:
            body += "<p>"+a("./daily/"+i["day"]+"/","PaperFathom 日报 · "+i["day"])+"</p>"
            issues.append(dict(day=i["day"],number=i["number"],groups={"mentions":[uid]}))
        # Auxiliary cards carry only their small display projection.
        keys = ("id","kind","title","title_zh","url","date","directions","domains","topics","sources",
                "level","authors","status","focus","brief","brief_en","ai_state","repository","venue_code","version",
                "title_en","event","attribution","published_at","news_level","eligible","action")
        others = [{k:y[k] for k in keys if k in y} for y in siblings]
        if not p and x.get("event"):
            body += "<p>"+a("./events/"+x["event"]+"/","查看事件时间线")+"</p>"
        context = dict(rows=[reader_paper(x) if p else x, *others], issues=issues)
        if p:
            context["next"] = self.papers[position+1]["id"] if position+1<len(self.papers) else None
        stamps = [x.get("changed"),x.get("added"),(x.get("ai") or {}).get("at"),
                  (x.get("study") or x.get("deep") or {}).get("checked"),(x.get("editorial") or {}).get("edited")]
        modified = max((s[:10] for s in stamps if s and re.fullmatch(r"\d{4}-\d\d-\d\d",s[:10])),default=None)
        self.page(slug(x),name,desc,body+"</article>",entity=entity,tags=tags,modified=modified,context=context,index=not p or x.get("level",2)>=2)

    def resource(self, url, item):
        x = item["papers"][0]
        card, name = item["card"], item["name"]
        info = card or x.get("repo_info") or {}
        category = ("模型卡" if card["kind"]=="models" else "数据集") if card else "GitHub 仓库"
        desc = category+" · "+name+" · 关联研究 "+title(x)
        body = '<article class="detail"><small>'+category+'</small><h1>'+e(name)+'</h1><p>'+e(self.tags(x))+'</p>'
        body += '<div class="actions">'+linkout(url,"访问资源")+'</div>'
        body += fields([("许可",info.get("license") or "待核实"),("最近推送",info.get("pushed") or info.get("updated")),
                        ("核验时间",info.get("checked") or x.get("cards_checked")),
                        ("访问条件","需要申请" if info.get("gated") else "以来源页面为准")])
        body += '<p>关联链接不代表官方身份或复现结果。</p><h2>关联论文</h2>'+self.listing(item["papers"])
        coverage=[r for r in self.news if r["url"].rstrip("/")==url.rstrip("/") or
                  url in r.get("attribution",{}).get("cited",[]) or
                  r["url"].startswith(url.rstrip("/")+"/releases/tag/")]
        if coverage:
            body+="<h2>相关报道</h2>"+self.listing(coverage)
        body+="</article>"
        entity = {"@type":("Dataset" if card["kind"]=="datasets" else "CreativeWork") if card else "SoftwareSourceCode",
                  "name":name,"url":url}
        if not card:
            entity["codeRepository"] = url
        self.page("code/"+item["id"],name+" · "+category,desc,body,entity=entity,context=dict(rows=item["papers"]+coverage,issues=[]))

    def digest_html(self,bundle):
        from .digest import COLUMNS, destination
        columns=bundle["columns"]
        entries={x["id"]:x for group in columns.values() for x in group}
        def jump(item,label):
            target=destination(item)
            if item.get("event") and self.rows[item["id"]]["event"]!=item["event"]:
                target="news/"+item["id"]
            return a("./"+route(target),label)
        body='<h2>今日速览</h2>'
        if bundle.get("summary"):
            body+='<small>AI 归纳 · 依据本期报道题名和论文摘要导读，社区动态未经独立核实</small>'
            for idx,p in enumerate(bundle["summary"],1):
                body+='<p>'+e(p["text"])+jump(entries[p["id"]],f"[{idx}]")+'</p>'
        else:
            body+='<p>按报道、研究和项目分栏选编 · '+e(" / ".join(bundle["outlets"]))+'</p>'
        for key,label in COLUMNS.items():
            if not columns.get(key):
                continue
            body+='<h2>'+label+'</h2>'
            for x in columns[key]:
                status="【更正或撤回提示】" if x["id"] in self.rows and warning(self.rows[x["id"]]) else ""
                body+='<div class="brief">'+jump(x,status+x["title"])+'<p>'+e(x["source"])+' · '+e(x["date"])+'</p>'
                if not status:
                    body+='<p>'+e(" · ".join(filter(None,[x.get("note"),x.get("reason"),x.get("license")])))+'</p>'
                body+='</div>'
        return body

    def journal(self):
        items = self.issues
        nav = '<div class="actions">'+a("./daily/archive/","历史合订本")+a("./rss.xml","RSS")+'</div>'
        months = defaultdict(list)
        names = {"tracking":"待跟踪论文 · 仅题录提示","featured":"今日必读","revisit":"历史优质论文回顾","preprints":"值得跟踪的预印本","notice":"更正与撤回","news":"科研热点","changes":"实质更新","archive":"历史补录",
                 "venues":"会刊动态","code":"最新开源","other":"其他方向",**self.data["axes"]["A"],**self.data["axes"]["B"]}
        brief_issues = [dict(day=i["day"],number=i["number"],revision=i["revision"]) for i in items]
        for pos, i in enumerate(items):
            i=dict(i,groups=ordered_groups(i))
            day = i["day"]
            name = ("PaperFathom 今日日报 · " if i.get("digest") else "PaperFathom 科研日报 · ")+day
            path = "daily/"+day
            months[day[:7]].append('<article>'+a("./"+route(path),f'{day} · 第 {i["number"]} 期 · r{i["revision"]}')+"</article>")
            body = f'<article class="detail daily"><h1>{name}</h1><p>第 {int(i["number"])} 期 · 修订 {int(i["revision"])} · '
            body += '发布 <time>'+e(i["published"])+'</time> · 更新 <time>'+e(i["updated"])+'</time></p>'+nav
            if i.get("stats"):
                s=i["stats"]
                partial=s["status"]!="success" or any(v!="success" for v in i.get("digest",{}).get("health",{}).values())
                body+='<p>'+("部分数据源更新完成，当前统计仍在补充。" if partial else "检索完成")+'</p><div class="issue-metrics">'
                metrics=[("indexed","新增收录"),("picks","今日精选"),("resources","新增开源"),("fulltext","新增全文")]
                if "frontier" in s:
                    metrics=[("frontier","前沿新作 · 7 日"),metrics[1],metrics[2],("versions","版本更新"),
                             metrics[0],metrics[3],("candidates","新增候选"),("pending","待复核"),("backfill","历史补录"),
                             ("published","当日发表"),("changed","版本与资源变化"),("abstracts","新增摘要解读")]
                if i.get("digest"):
                    metrics=[("reports","科技新闻"),("events","热点事件"),("frontier","前沿新作 · 7 日"),("resources","新增开源")]+[
                        pair for pair in metrics if pair[0] not in ("frontier","resources")]
                for index,(field,caption) in enumerate(metrics):
                    if index==4:
                        body+='</div><details><summary>检索明细</summary><div>'
                    n=len(s[field])
                    is_news=field in ("reports","events")
                    dest="news" if is_news else "code" if field=="resources" else "papers"
                    value=str(n) if n or (s.get("news_status") if is_news else s["status"])=="success" else "—"
                    body+=a("./"+dest+"/?issue="+day+"&metric="+field,caption+" "+value)
                body+="</div>"+("</details>" if len(metrics)>4 else "")
            for offset, caption in ((1,"上一期"),(-1,"下一期")):
                if 0<=pos+offset<len(items):
                    body += a("./"+route("daily/"+items[pos+offset]["day"]), caption)+"　"
            if i.get("zero"):
                body+="<p>今日检索完成，暂无符合收录标准的新论文。</p>"
            if i.get("digest"):
                body+=self.digest_html(i["digest"])
            elif i.get("overview",{}).get("items"):
                body+="<h2>今日科研速览</h2><p>"+("AI 选编 · " if i["overview"]["method"]=="selection" else "规则选编 · ")
                for n,part in enumerate(i["overview"]["items"],1):
                    x=self.rows[part["id"]]
                    if not warning(x):
                        body+=e(part["text"])+a("./"+route(slug(x)),f"[{n}]")+" "
                body+="</p>"
            if not i.get("digest") and i.get("projects"):
                body+="<h2>开源模型与数据集</h2>"+" · ".join(a("./"+route("code/"+p["id"]),p["title"]) for p in i["projects"])
            if i.get("policy") and not i["groups"].get("featured") and not i.get("stats"):
                body += "<p>今日暂无达到精选标准的新论文。</p>"
            for k, keys in ({} if i.get("digest") else i["groups"]).items():
                body += '<h2 id="part-'+e(k)+'">'+e(names.get(k,k))+'</h2>'
                for uid in keys:
                    x = self.rows[uid]
                    label = i.get("headlines",{}).get(uid,title(x))
                    target = slug(x)
                    if k=="code" and x.get("repository"):
                        r = self.resources[x["repository"]]
                        target,label = "code/"+r["id"],r["name"]
                    alert = "【更正或撤回提示】" if warning(x) else ""
                    body += '<div class="brief">'+a("./"+route(target),alert+label)
                    if not alert and k!="code" and uid in i.get("briefs",{}):
                        body += '<p>AI 导读 · '+e(i["briefs"][uid]["text"])+'</p>'
                    if k=="revisit":
                        note=i["retrospective"][uid]
                        body+='<p>'+e("原始发布日期 "+note["date"]+" · 首次收录 "+(note["admitted"] or "未记录")+" · "+note["reason"])+'</p>'
                    if k=="featured":
                        body += '<p>'+e(x.get("reason",""))+' · 摘要级跟踪，待全文评价</p>'
                    body += '<small>'+linkout(x["url"],"来源")+'</small></div>'
            body += "</article>" if i.get("digest") else a("./papers/","完整论文库")+"</article>"
            desc = f'{day} 第 {i["number"]} 期 · '+"、".join(names.get(k,k) for k in i["groups"])
            if i.get("digest"):
                desc=day+" 科技新闻、实时快讯、学术论文与开源资源 · 第 "+str(i["number"])+" 期"
            entity = {"@type":"Article","headline":name,"datePublished":i["published"],"dateModified":i["updated"]}
            keys = ("id","kind","title","url","sources","date","repository","question","status","event_notice","action","evidence","directions","domains","topics","alerts","first_indexed_at")
            picked = dict.fromkeys(x["id"] for key in sorted(i.get("digest",{}).get("columns",{})) for x in i["digest"]["columns"][key]
                                   if x["id"] in self.rows) if i.get("digest") else dict.fromkeys(uid for group in i["groups"].values() for uid in group)
            for lead in i.get("overview",{}).get("items",[]):
                picked[lead["id"]]=None
            neighbors = [*brief_issues[max(0,pos-1):pos],i,*brief_issues[pos+1:pos+2]]
            context = dict(rows=[{k:self.rows[uid][k] for k in keys if k in self.rows[uid]} for uid in picked],
                           issues=neighbors)
            self.page(path,name,desc,body,entity=entity,modified=i["updated"][:10],context=context)
            if not pos:
                self.page("daily","PaperFathom 今日日报", "最新一期和历史目录 · "+desc,
                          '<p>'+a("./papers/","全部论文")+' · '+a("./"+route(path),"本期永久链接 · "+day)+'</p>'+body,entity={"@type":"CollectionPage"},context=context)
        if not items:
            self.page("daily","今日日报","日刊发布记录",'<h1>今日日报</h1>'+nav+"<p>暂无已编发的日报。</p>")
        archive = '<h1>日报历史合订本</h1><section class="detail">'
        for month, articles in months.items():
            archive += "<details open><summary>"+e(month)+"</summary>"+"".join(articles)+"</details>"
        self.page("daily/archive","日报历史合订本","按年月与日期浏览 PaperFathom 今日日报、期号和修订记录。",archive+"</section>",
                  entity={"@type":"CollectionPage"}, context=dict(rows=[],issues=brief_issues))

    def shelves(self):
        from collections import Counter
        from .classifier import load_rules
        from urllib.parse import urlencode
        watch=load_rules(self.root)["watchlist"]
        hosts={x[0]:x for x in watch["conference_identity"]}
        groups=collections(self.all_papers)
        self.venue_index={k:v.get("venue") for k,v in groups.items()}
        for code in ("remote-sensing","ijgi"):
            old={edition_year(r) for r in self.all_papers if r.get("publisher_rule") and (r.get("venue_code") or "").lower().replace(" ","-")==code}
            if old:
                for suffix in [""]+["/"+y for y in old if y]:
                    self.page("venues/"+code+suffix,"历史期刊目录","该出版来源不再纳入检索。",
                              "<h1>历史期刊目录</h1><p>该出版来源已移出，原论文链接保持有效。</p>"+a("./papers/journals/","期刊"),index=False)
        if "venues/miccai/2026" in groups and "venues/miccai/2027" not in groups:
            self.page("venues/miccai/2027","MICCAI 年度更正","早期档案按卷期年份归组，已更正为会议年份。",
                      "<h1>MICCAI 会议年度已校正</h1>",forward="venues/miccai/2026")
        menu={"venues":"","papers":""}
        for key,g in groups.items():
            if key.startswith("venues/") and key.count("/")>1:
                continue
            menu[key.split("/")[0]]+=a("./"+route(key),g["zh"]+" · "+str(len(g["ids"])))
        for key,g in groups.items():
            rows=[self.rows[k] for k in g["ids"]]
            code=g.get("venue")
            desc=g.get("question","本站已发表记录的局部覆盖，非完整录用或发文总量。")
            body='<section class="detail"><small>PaperFathom · '+e(g["en"])+'</small><h1>'+e(g["zh"])+'</h1><p>'+e(desc)+'</p>'
            if code:
                base="/".join(key.split("/")[:2])
                candidates=[r for r in self.all_papers if r.get("venue_code")==code and (key==base or edition_year(r)==key.split("/")[-1])]
                body+=f'<p>已核对候选 {len(candidates)} · 正式发表并收录 {len(rows)}</p><div class="pills">'
                for other,v in sorted(groups.items(),reverse=True):
                    if v.get("venue")==code:
                        body+=a("./"+route(other),other.split("/")[-1] if other!=base else "全部年份")
                body+='</div>'
                if code in hosts:
                    body+=linkout("https://"+hosts[code][3],hosts[code][1])
                body+="<p>"+e(" · ".join(k+" "+str(n) for k,n in Counter(x.get("track") or "轨道未标注" for x in rows).items()))+"</p>"
            else:
                related=[(len(set(g["ids"]) & set(v["ids"])),k,v["zh"]) for k,v in groups.items() if not v.get("venue") and key!=k]
                body+='<div class="pills">'+''.join(a("./"+route(k),name) for n,k,name in sorted(related,reverse=True)[:4] if n)+'</div>'
            body+='<p>'+e(" · ".join(y+" 年 "+str(n) for y,n in sorted(Counter(edition_year(x) for x in rows).items()) if y))+'</p>'
            dims=Counter(k for x in rows for k in x.get("directions",[]))
            body+='<p>'+e(" · ".join(self.data["axes"]["A"].get(k,k)+" "+str(n) for k,n in dims.most_common()))+'</p>'
            for label,field in (("模型","models"),("数据集","datasets"),("论文类型","类型")):
                values=Counter(k for x in rows for k in (x.get("facets",{}).get(field,[]) if field=="类型" else x.get(field,[])))
                if values:
                    body+='<p>'+label+" · "+e("、".join(k for k,n in values.most_common(8)))+'</p>'
            body+='<p>重点跟踪 '+str(sum(x.get("level",0)>=3 for x in rows))+' · 代码线索 '+str(sum(bool(x.get("repository")) for x in rows))+'</p>'
            body+=a("./papers/?"+urlencode(dict(collection=key)),"在论文库中筛选")+'</section><section>'
            for x in rows:
                line=" · ".join(str(s) for s in (x["date"],x.get("volume"),x.get("issue"),x.get("track"),"代码" if x.get("repository") else "") if s)
                body+='<article class="mini"><small>'+e(line)+'</small><h3>'+self.item(x)+'</h3></article>'
            self.page(key,g["zh"],g["zh"]+" · "+desc,body+"</section>",entity={"@type":"CollectionPage"})
        return {k:'<div class="pills">'+v+'</div>' for k,v in menu.items()}

    def trending(self):
        pulse=self.data.get("pulse",{})
        events=pulse.get("events",[])
        cards=[]
        projects=[]
        for x in events:
            key="trending/"+x["id"]
            cards.append('<article>'+a("./"+route(key),x["title"])+'<p>'+e(" · ".join(x["platforms"]))+' · '+e(x["seen"])+'</p></article>')
            desc=" · ".join(x["platforms"])+" · "+x["title"]+" · 公开互动快照"
            body='<section class="detail"><h1>'+e(x["title"])+'</h1><p>社区观测 · '+e(x["seen"])+' · 定时采样，未经独立核实。</p>'
            for obs in x["items"]:
                platform=obs["platform"]
                body+='<h2>'+e(platform)+'</h2><p>'+linkout(obs["url"],obs["title"])+'</p>'
                if obs.get("discussion"):
                    body+='<p>'+linkout(obs["discussion"],"查看社区讨论")+'</p>'
                body+=fields([(k,str(n)) for k,n in zip(pulse["units"][platform],obs["counts"]) if n is not None])
                body+='<p>'+e(obs.get("description") or obs.get("task") or "")+'</p>'
            for uid in x["papers"]+([x["news"]] if x["news"] else []):
                body+='<p>'+a("./"+slug(self.rows[uid])+"/",title(self.rows[uid]))+'</p>'
            if x["rid"]:
                target="code/"+x["rid"]
                if x["url"] not in self.resources:
                    projects.append('<article>'+a("./"+route(target),x["title"])+'</article>')
                    self.page(target,x["title"]+" · 开源资源",desc,body+a("./"+route(key),"查看社区观测")+"</section>",
                              modified=x["updated"][:10])
                body+=a("./"+route(target),"查看资源")
            self.page(key,x["title"]+" · 实时快讯",desc,body+"</section>",modified=x["seen"][:10])
        wire=sorted((r for r in self.news if r.get("eligible") and r["reports"][0]==r["id"]),
                    key=lambda x:x["event_at"],reverse=True)
        feed="".join("<article><small>"+e(x["event_at"])+" · "+e(x["nature"])+"</small><h2>"+
                     a("./events/"+x["event"]+"/",title(x))+"</h2><p>"+e(x["brief"])+"</p></article>" for x in wire[:24])
        self.page("trending","实时快讯","按发布时间和实质进展浏览科技、科研开源与财经市场快讯，支持检索历史报道。",
                  '<h1>实时快讯</h1>'+feed+'<h2>社区与开源</h2><p>定时采集 · 最近观测 '+e(pulse.get("stamp") or "暂无数据")+'</p><section>'+"".join(cards)+'</section>',
                  entity={"@type":"CollectionPage"})
        return "".join(cards[:4]),"".join(projects)

    def sections(self):
        trending,projects=self.trending()
        menus=self.shelves()
        papers, news = self.papers, self.news
        ranked = sorted(papers,key=lambda x:x.get("level",0),reverse=True)
        links = ''.join('<article>'+a("./code/"+r["id"]+"/",r["name"])+'</article>' for r in self.resources.values())
        lead = '<div class="hero"><div><small>PaperFathom</small><h1>科研总览</h1></div>'+a("./daily/","今日日报")+'</div>'
        project_ids={r["id"] for r in self.resources.values()}|{x["rid"] for x in self.data.get("pulse",{}).get("events",[]) if x.get("rid")}
        lead += f'<p>{len(papers)} 篇论文 · {len(news)} 条报道 · {len(project_ids)} 个资源</p>'
        if self.issues and self.issues[0].get("stats"):
            recent=self.issues[0]
            admitted=recent["stats"]["indexed"]
            n=str(len(admitted)) if admitted or recent["stats"]["status"]=="success" else "—"
            lead+="<p>"+a("./papers/?issue="+recent["day"]+"&metric=indexed",recent["day"]+" · 新增收录 "+n)+"</p>"
        lead += '<div class="cols"><section><h2>论文选读</h2>'+self.listing(ranked[:6])+'</section>'
        lead += '<section><h2>科研动态</h2>'+self.listing([r for r in news if r.get("eligible") and r["reports"][0]==r["id"]][:4])+'</section></div>'
        lead+='<section><h2>'+a("./trending/","实时快讯")+'</h2>'+trending+'</section>'
        lead+='<section><h2>'+a("./code/","开源项目与模型")+'</h2>'+projects.split("</article>")[0]+("</article>" if projects else "")+'</section>'
        lead+='<p>'+a("./papers/","全部论文")+' · '+a("./venues/","重点会刊")+'</p>'
        self.page("",BRAND,"探索学术之海，洞见科研前沿。每日追踪计算机视觉、多模态、世界模型、医学影像和遥感影像论文。",lead)
        hours=str(self.data["meta"].get("news_window",24))
        for section, rows, brief in [("papers",papers,"学术研究目录，按稳定论文标识聚合多个来源。"),
                                      ("news",news,f"最近 {hours} 小时科技与财经事件关注度 TOP 10，持续追踪原始报道和实质进展。")]:
            count = max(1,(len(rows)+11)//12)
            def index(n):
                return section if n==1 else f"{section}/page/{n}"
            for n in range(1,count+1):
                name = LABEL[section]+(f" · 第 {n} 页" if n>1 else "")
                content = '<h1>'+name+'</h1><section>'+self.listing(rows[(n-1)*12:n*12])+'</section><div class="pager">'
                if section=="news" and n==1:
                    from .news import ranking
                    chart=ranking(rows,hours)
                    top="".join("<li>"+a("./events/"+r["event"]+"/",title(r))+"<p>"+e(r["brief"])+"</p></li>" for r in chart)
                    content=f'<h1>热点新闻 · TOP 10</h1>'+a("./events/","事件归档")+f"<h2>近 {hours} 小时</h2><ol>"+top+'</ol><div class="pager">'
                if section=="papers" and n==1:
                    content=content.replace("</h1>","</h1>"+menus["papers"],1)
                for j,caption in ((n-1,"上一页"),(n+1,"下一页")):
                    if 1<=j<=count:
                        content += a("./"+route(index(j)),caption)
                self.page(index(n),name,brief+f"第 {n} 页。",content+"</div>",entity={"@type":"CollectionPage"})
        from .digest import local
        last=self.data["meta"].get("tasks",{}).get("papers",{}).get("last_success_day") or self.data["meta"]["day"]
        for sub,caption,scope,rows in [
                ("latest","最新",last+" · 按北京时间首次正式收录，含历史补录。",
                 [r for r in papers if local(r.get("first_indexed_at"))==last]),
                ("preprints","预印","按原始平台核验，已正式发表的同一研究归入会刊。",
                 [r for r in papers if r.get("publication")=="preprint"]),
                ("conferences","会议","已核实会议论文。轨道和展示形式分别记录。",
                 [r for r in papers if r.get("publication")=="conference"]),
                ("journals","期刊","JCR 2026 · JIF 2025 按学科核验，不计入论文质量分。",
                 [r for r in papers if r.get("publication")=="journal"]),
                ("explore","探索","从专题与研究方向发现论文。",ranked[:12])]:
            body='<h1>学术论文 · '+caption+"</h1><p>"+e(scope)+"</p>"
            body+=menus["papers"] if sub=="explore" else ""
            self.page("papers/"+sub,"学术论文 · "+caption,scope,body+"<section>"+self.listing(rows)+"</section>",entity={"@type":"CollectionPage"})
        selected = [r for r in papers if r.get("venue_code") and r["status"]=="published"]
        self.page("venues","计算机视觉与人工智能顶会顶刊","按会刊匹配的已发表论文，预印本单独标记。",
                  "<h1>顶会顶刊</h1>"+menus["venues"]+"<section>"+self.listing(selected[:36])+"</section>",entity={"@type":"CollectionPage"})
        self.page("code","开源资源","与论文相关的代码仓库、模型和数据集，标注许可及核验信息。",
                  "<h1>开源资源</h1><section>"+links+projects+"</section>", entity={"@type":"CollectionPage"})
        for k,desc,extra in [
            ("saved","收藏与阅读进度只存储在本机浏览器，请启用 JavaScript 查看。",""),
            ("search","启用 JavaScript 即可搜索论文、作者、模型和 DOI。",a("./papers/","浏览论文")),
            ("mail","邮件服务尚未启用，不收集邮箱。可订阅今日日报。",a("./rss.xml","订阅 RSS")),
            ("feedback","站内留言板、问题追踪与版本记录。","<p>请启用 JavaScript 查看留言服务的连接状态和更新日志。</p>"),
            ("thanks","PaperFathom 独立开发，代码使用 MIT 许可。论文、新闻与资源归原权利人所有。",
             " · ".join(a("https://github.com/"+s,s) for s in ("KKKKhazix/AIHOT","ChunXiaostudy/AI4Health-Hub","wuyoscar/AISafetyHot"))+
             "<p>"+e(" · ".join(self.data["sources"][k] for k in sorted(self.data["sources"])))+"</p>")]:
            self.page(k,LABEL[k],desc,f'<section class="detail"><h1>{LABEL[k]}</h1><p>{desc}</p>{extra}</section>')
        self.page("404","页面未找到","此网址没有对应的公开内容。",
                  '<section class="detail lost"><img src="'+self.base+'mark.svg" width="56" alt="PaperFathom"><small>404　/　PaperFathom</small>'
                  '<h1>没有找到这一页</h1><p>请核对论文、新闻、资源标识或日报日期。你也可以通过题名或 DOI 查找。</p>'
                  '<div class="actions">'+a("./","返回首页")+a("./search/","站内搜索")+a("./papers/latest/","学术论文")+a("./daily/","最新日报")+"</div></section>")

    def first_views(self):
        """Use the browser's own view functions once, without a DOM or a Node server."""
        import subprocess
        request = {k:v["context"] for k,v in self.pending.items()}
        proc = subprocess.run(["node",str(self.root/"web/prerender.cjs"),str(self.dest)],
                              input=json.dumps(request,ensure_ascii=False).encode(),capture_output=True,timeout=90)
        if proc.returncode:
            reason=re.search(rb"(?:Type|Reference|Syntax|Range)?Error: [^\r\n]+",proc.stderr)
            message=reason[0].decode("utf8","replace")[:120] if reason else "renderer failed"
            raise ValueError("Static views: "+re.sub(r"(?:[A-Za-z]:)?[\\/].*","[path]",message))
        self.rendered=json.loads(proc.stdout)
        if self.rendered.keys()!=request.keys():
            raise ValueError("missing first view")
        for key,kwargs in self.pending.items():
            self.page(key,**kwargs)

    def build(self):
        for file in ASSETS:
            raw = (self.root/"web"/file).read_bytes()
            self.write(file,raw)
        records = json.loads((self.dest/"start.json").read_bytes())
        self.files.update({"catalog.json","start.json",records["reading"][2:],records["wire"][2:],records["library"][2:],*(s[2:] for s in records["search"])})
        for url in records["search"]:
            self.files.update(r["part"][2:] for r in json.loads((self.dest/url).read_bytes()))
        self.sections()
        self.journal()
        self.first_views()
        for n,x in enumerate(self.papers):
            self.document(x,n)
        for x in self.all_papers:
            if x.get("level",2)<2:
                self.document(x,len(self.papers))
        leads=[]
        known={x["event"] for x in self.news if x.get("event")}
        flashes={x["event"]:x["event_at"] for x in self.news if x.get("eligible") and x["reports"][0]==x["id"]}
        self.write("flashes.json",json.dumps(dict(stamp=self.data["meta"]["stamp"],events=flashes,revision=records["revision"]),
                   sort_keys=True,separators=(",",":")).encode())
        for x in self.news:
            self.document(x)
            if not x.get("event") or x["reports"][0]!=x["id"]:
                continue
            key="events/"+x["event"]
            leads.append("<p>"+a("./"+key+"/",title(x))+"</p>")
            reports=[self.rows[k] for k in x["reports"]]
            for report in reports:
                for alias in report.get("event_aliases",[]):
                    if alias not in known:
                        known.add(alias)
                        self.page("events/"+alias,title(x),x["title"],"<h1>"+e(title(x))+"</h1>"+a("./"+key+"/",title(x)),forward=key)
            body='<section class="detail"><h1>'+e(title(x))+'</h1>'
            if x.get("brief"):
                body+='<p>'+e(x.get("news_level","")+" · "+x["brief"])+'</p>'
                story=self.rows[x.get("summary_from",x["id"])].get("story",{})
                for k,h in (("overview","事件概览"),("highlights","核心看点"),("reason","关注理由"),("impact","可能影响")):
                    if story.get(k):
                        body+="<h2>"+h+"</h2><p>"+e(story[k])+"</p>"
                for field,label in (("data","核心数据"),("companies","涉及企业"),("industries","涉及行业"),("reaction","已报道的市场反应"),("risk","风险与不确定性")):
                    text=story.get("market",{}).get(field)
                    if text:
                        body+="<h2>"+label+"</h2><p>"+e(text)+"</p>"
            body+="<h2>报道时间线</h2>"
            for item in reports:
                body+='<p>'+e(item["published_at"])+" · "+self.item(item)+" · "+a(item["url"],"原文")+"</p>"+indicator_credit(item)
            cited=list(dict.fromkeys(u for item in reports for u in item.get("attribution",{}).get("cited",[])))
            if cited:
                body+="<h2>报道引用的论文与资源</h2>"+"".join("<p>"+linkout(u,u.split("//",1)[1])+"</p>" for u in cited)
            connected={l["id"] for item in reports for l in item.get("links",[]) if l["id"] in self.rows and l.get("by")!="mention"}
            mini=[{k:self.rows[uid][k] for k in ("title","id","date","kind","level","sources","title_zh") if k in self.rows[uid]}
                  for uid in sorted(connected)]
            self.write("chunks/"+x["event"]+".json",json.dumps(reports+mini,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
            self.page(key,title(x)+" · 事件",x.get("brief") or x["title"],body+"</section>",
                      modified=reports[-1]["date"],context=dict(rows=reports+mini,issues=[]))
        self.page("events","事件档案","按新闻报道追溯事件与来源。","<h1>事件档案</h1>"+"".join(leads))
        for url, r in self.resources.items():
            self.resource(url,r)
        redirects = {"home":"", **{"papers/"+k:"papers/"+v for k,v in aliases(self.data["rows"]).items()}}
        for key, new in redirects.items():
            self.page(key,"访问 PaperFathom","该页面已合并到规范网址。","<h1>访问 PaperFathom</h1>"+a("./"+route(new),"打开页面"),forward=new)
        for name,raw in sitemap(self.urls).items():
            ET.fromstring(raw)
            self.write(name,raw)
        raw = feed(self.issues,self.rows,self.base)
        ET.fromstring(raw)
        self.write("rss.xml",raw)
        if self.targets-self.files:
            raise ValueError("missing internal link "+str(sorted(self.targets-self.files)[:2]))
        if inventory(self.dest)!=self.files:
            raise ValueError("site manifest mismatch")
        sizes = checked_sizes(self.dest,self.files,parallel=os.name=="nt" and len(self.files)>=256)
        total = sum(sizes.values())
        if total >= 1_000_000_000:
            raise ValueError("published site size limit")
        if total>=750_000_000:
            print("::warning::Review Pages capacity before expanding coverage")
        html = [v for k,v in sizes.items() if k.endswith(".html")]
        return dict(html=len(html),trending=len(self.data.get("pulse",{}).get("events",[])),papers=len(self.all_papers),indexed=len(self.papers),news=len(self.news),resources=sum(s.startswith("code/r-") for s in sizes),
                    issues=len(self.issues),urls=len(self.urls),sitemaps=sum(k.startswith("sitemap") for k in sizes),
                    bytes=total,average_html=sum(html)//len(html),max_html=max(html),
                    home=sum(sizes[k] for k in ("index.html","style.css","app.js","preferences.js","mark.svg","start.json")))


def checked_sizes(root, names, *, parallel=False):
    """Read back every staged byte. Bound outstanding reads and report errors in manifest order."""
    def verify(name):
        raw = (root/name).read_bytes()
        inspect_file("site/"+name,raw)
        return name,len(raw)

    ordered = sorted(names)
    if not parallel:
        return dict(map(verify,ordered))
    sizes = {}
    # The first read of newly written files can stall on Windows. No shared writes.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for start in range(0,len(ordered),128):
            sizes.update(pool.map(verify,ordered[start:start+128]))
    return sizes


def permitted(name):
    if name in (*ASSETS,"catalog.json","start.json","rss.xml","404.html"):
        return True
    if name=="flashes.json" or re.fullmatch(r"chunks/event-[a-f0-9]{24}\.json",name) or CHUNK.fullmatch(name) or re.fullmatch(r"sitemap(?:-\d{3,})?\.xml",name):
        return True
    if name=="index.html":
        return True
    if not name.endswith("/index.html"):
        return False
    key = name[:-11]
    return key in LABEL or key=="home" or bool(ROUTE.fullmatch(key))


def inventory(root):
    files = set()
    todo = [root]
    while todo:
        path = todo.pop()
        if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&1024:
            raise ValueError("link in publication directory")
        name = path.relative_to(root).as_posix()
        if path.is_dir():
            children = list(path.iterdir())
            if not children and path!=root:
                raise ValueError("unexpected empty directory")
            todo.extend(children)
        elif path.is_file() and permitted(name):
            files.add(name)
        else:
            raise ValueError("unexpected deployment files")
    return files


@contextmanager
def stage(root, catalog, views, encode):
    """Build beside site. Never remove an unknown file or follow a directory link."""
    start = time.monotonic()
    target = root/"site"
    if target.exists() or target.is_symlink():
        inventory(target)
    with tempfile.TemporaryDirectory(dir=root,prefix=".ssg-") as folder:
        stage = Path(folder)/"next"
        stage.mkdir()
        (stage/"catalog.json").write_bytes(encode(catalog))
        views(stage,catalog)
        stats = Site(root,stage,catalog).build()
        yield stats
        old = Path(folder)/"previous"
        if target.exists():
            inventory(target)
            target.rename(old)
        try:
            stage.rename(target)
        except OSError:
            if old.exists():
                old.rename(target)
            raise
    stats["seconds"] = round(time.monotonic()-start,2)
    print("Static publication",json.dumps(stats,sort_keys=True))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary and os.environ.get("GITHUB_ACTIONS")=="true":
        with open(summary,"a",encoding="utf8") as report:
            report.write("### PaperFathom static build\n\n|Metric|Value|\n|---|---:|\n")
            for key,value in stats.items():
                report.write(f"|{key}|{value}|\n")
