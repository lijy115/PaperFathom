"""Validated rule contracts and conservative title/abstract matching."""
import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def indicator_feed():
    """Pin Eurostat's published Atom link and allow no other query parameters."""
    portlet="estatsearchportlet_WAR_estatsearchportlet_INSTANCE_OaTpFrwlabNK"
    return ("https://ec.europa.eu/eurostat/news/euro-indicators?"
            f"_{portlet}_collection=CAT_PREREL&_{portlet}_pageNumber=1&_{portlet}_pageSize=11&"
            f"_{portlet}_sort=lastUpdateDate&p_p_cacheability=cacheLevelPage&p_p_id={portlet}"
            "&p_p_lifecycle=2&p_p_mode=view&p_p_resource_id=atom&p_p_state=normal")


def _unique(pairs):
    out = {}
    for name, value in pairs:
        if name in out:
            raise ValueError("duplicate key")
        out[name] = value
    return out


def _require(ok, field):
    if not ok:
        raise ValueError(field)


def validate(r):
    src, kw, watch, tax, score = (r[k] for k in
                                  ("sources", "keywords", "watchlist", "taxonomy", "scoring"))
    for block in r.values():
        _require(re.fullmatch(r"\d+\.\d+", block["version"]), "rule version")
    dims = tax["dimensions"]
    _require(set(dims) == set("ABCDEFGHIJKL"), "dimensions")
    for dim in dims.values():
        values = dim["values"]
        labels = list(values.values()) if isinstance(values, dict) else values
        _require(dim["name"] and isinstance(labels, list) and labels
                 and all(isinstance(v, str) and v.strip() for v in labels)
                 and len(labels) == len(set(labels)), "labels")
    for axis, size in (("A", 10), ("B", 5)):
        _require(set(dims[axis]["values"]) == {f"{axis}{i:02}" for i in range(int(axis=="A"), size+1)}, axis)
    for scale in "RQP":
        weights = score["quality"][scale]
        _require(sum(weights.values())==100 and all(type(v)==int and v>0 for v in weights.values()),scale)
    _require(set(watch["journals"]) == set(watch["venue_names"]), "journal aliases")
    terms = kw["terms"]
    _require(terms and kw["news"], "empty keyword groups")
    for words in [*terms.values(), *kw["news"].values(), *kw["ambiguous"].values(),
                  kw["exclude_titles"], *(watch[k] for k in
                  ("conferences", "journals", "tracks", "institutions", "projects", "models", "datasets"))]:
        _require(isinstance(words, list) and words and all(isinstance(w, str) and w.strip()
                 for w in words) and len(set(words)) == len(words), "empty or duplicate list")
    vocabulary = {word for words in terms.values() for word in words}
    _require(kw["ambiguous"].keys() <= vocabulary, "unused disambiguation rule")
    _require(all(normalized(word) for word in vocabulary), "empty normalized term")
    _require(set(kw["directions"]) == set(dims["A"]["values"]) and
             set(kw["domains"]) == {"B02", "B03"}, "axes")
    _require(kw["directions"]["A03"] == ["world"], "world model evidence")
    for rules in (kw["directions"], kw["domains"]):
        for groups in rules.values():
            _require(isinstance(groups, list) and groups and all(isinstance(g, str) and
                     set(g.split("+")) <= terms.keys() for g in groups), "axis rule")
    _require(set(watch["topics"]) == {f"T{i:02}" for i in range(1, 13)}, "topics")
    for label, *groups in watch["topics"].values():
        _require(label and groups and set(groups) <= terms.keys(), "topic rule")
    _require(len({q[0] for q in kw["queries"]}) == len(kw["queries"]) >= 10, "queries")
    for label, query, *groups in kw["queries"]:
        _require(label and query.strip() and groups and all(isinstance(g, list) and g
                 and set(g) <= terms.keys() for g in groups), "query rule")
    for key, upper in (("pages", 10), ("page_size", 50), ("daily_page_size", 50), ("timeout", 90), ("retries", 3),
                       ("window_days", 3650), ("daily_days", 14), ("feed_days", 365)):
        _require(type(src[key]) is int and int(key != "retries") <= src[key] <= upper, key)
    for config,field,maximum in ((src,"preprint_pages",32),(src.get("crossref_walk",{}),"primary_pages",6)):
        value=config.get(field,1)
        _require(type(value) is int and 1<=value<=maximum,field)
    retry_rows=src.get("crossref_walk",{}).get("retry_rows",350)
    _require(type(retry_rows) is int and 1<=retry_rows<=1000,"Crossref retry rows")
    for lane,bound in src.get("lanes",{}).items():
        _require(isinstance(bound,list) and len(bound)==2 and all(type(n) is int and n>0 for n in bound),
                 "recovery lane "+lane)
    for key in ("pubmed","hf","arxiv"):
        rule=src["sources"].get(key,{})
        for field,upper in (("resume_size",100),("resume_pages",10),("primary_pages",4)):
            n=rule.get(field,1)
            _require(type(n) is int and 1<=n<=upper,field)
    limits = {"arxiv": 3, "pubmed": 0.5, "hf": 1, "crossref": 1}
    _require(src["sources"].keys() >= limits.keys() and len(src["sources"]) >= 6, "sources")
    for name, spec in {**src["sources"], **src.get("daily_feeds",{}), **src.get("extensions",{}),**src.get("preprints",{})}.items():
        url = urlsplit(spec["url"])
        treasury=(name=="hktreasury" and spec.get("adapter")=="hkfinance" and
                  spec["url"]=="https://api.data.gov.hk/v1/pressrelease/search?official=sfst")
        uk=(name=="uktreasury" and spec.get("adapter")=="treasury" and
            spec["url"]=="https://www.gov.uk/search/news-and-communications.atom?organisations%5B%5D=hm-treasury")
        indicators=(name=="eurostat" and spec.get("adapter")=="indicators" and spec["url"]==indicator_feed())
        _require(url.scheme == "https" and url.hostname and not url.username and (not url.query or treasury or uk or indicators)
                 and not url.fragment and spec["delay"] >= limits.get(name, 1)
                 and spec["kind"] == ("paper" if name in limits or name=="epmc" or name in src.get("preprints",{}) else "news")
                 and spec["label"] and spec["date"] and spec["weight"] > 0, "source policy")
    _require(score["academic"] == dict(P=4, I=5, E=6, G=3, T=2)
             and score["bands"] == dict(S=90, A=80, B=70, C=55, D=0)
             and score["unknown"] == "U" and set(score["evidence"]) == {f"E{i}" for i in range(5)}
             and len(score["axes"]) == len(set(score["axes"])) == 5
             and score["eligibility"]["minimum"] == "E2"
             and score["eligibility"]["require_all_dimensions"] is True, "evidence gate")
    _require(score["scope"]==dict(title=25,goal=30,method=20,task=15,support=10),"scope")
    gate = score["eligibility"]
    _require(type(gate.get("independent_reviews")) is int and gate["independent_reviews"] >= 2
             and type(gate.get("review_gap")) is int and 0 < gate["review_gap"] <= 100,
             "independent review policy")
    if "event_attention" in score:
        scheme = score["event_attention"]
        if "balance" in scheme:
            _require(sum(scheme["balance"].values())==100 and scheme["periods"]==[1,6,12,24,72,168,720], "event windows")
        _require(scheme["windows"] == [24,72,168,720] and
                 scheme["weights"] == dict(recency=40, independent=30, progress=20,evidence=10),
                 "event attention")
    news = score["news"]
    weights = news["weights"]
    # Version 1.0 described the six-hour interval in the plan only.
    recent = news.get("recent_source_hours", 6 if score["version"] == "1.0" else None)
    scales = [recent, news["window_hours"], news["half_life_hours"], *weights.values()]
    _require(set(weights) == {"independent", "official", "new_sources", "progress", "community"}
             and all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in scales)
             and recent <= news["window_hours"] and news["window_hours"] in score.get("event_attention",{}).get("periods",[24,72,168,720]), "news policy")


def load_rules(root=ROOT):
    rules = {key: json.loads((root / "rules" / (key + ".yaml")).read_text("utf-8"),
                             object_pairs_hook=_unique)
             for key in ("keywords", "sources", "watchlist", "taxonomy", "scoring")}
    validate(rules)
    return rules


def normalized(text):
    return re.sub(r"[\W_]+", " ", unicodedata.normalize("NFKC", text or "").casefold()).strip()


@lru_cache(maxsize=1024)
def _pattern(term):
    phrase = normalized(term)
    if not phrase.isascii():
        return re.compile(re.escape(phrase))
    return re.compile(r"(?<![a-z0-9])" + re.escape(phrase) + r"s?(?![a-z0-9])")


def contains(text, term):
    return bool(_pattern(term).search(text))


def classify(item, r, *, historical=False):
    kw = r["keywords"]
    title = normalized(item["title"])
    body = normalized(item.get("abstract"))
    text = title + " " + body
    if any(contains(title, word) for word in kw["exclude_titles"]):
        return None
    hit = {}
    for group, words in kw["terms"].items():
        # "Real-world modeling" describes a setting, not a learned world model.
        evidence = re.sub(r"\breal world\b", " ", text) if group == "world" else text
        for word in words:
            context = kw["ambiguous"].get(word)
            if context and not any(contains(text, t) for t in context):
                continue
            if contains(evidence, word):
                hit[group] = word
                break

    def axis(key):
        return [code for code, options in kw[key].items()
                if any(set(option.split("+")) <= hit.keys() for option in options)]

    topics = [code for code, (_, *terms) in r["watchlist"]["topics"].items()
              if set(terms) <= hit.keys()]
    queries = [label for label, _, *options in kw["queries"]
               if any(set(group) <= hit.keys() for group in options)]
    domains = axis("domains")
    directions = axis("directions")
    if historical and not domains and directions and item.get("kind")!="news":
        domains=["B01"]
    elif not historical and item.get("kind") != "news":
        scope = kw["scope"]
        has = lambda group: any(contains(title,w) for w in scope[group])
        if has("peripheral") and not re.search("action conditioned|visual navigation|latent dynamics",title):
            directions = []
            topics = []
        if has("vertical"):
            domains = ["B04"]
        elif has("geo") or ("hyperspectral" in hit and any(contains(body,t) for t in scope["geo"])):
            if "B03" not in domains:
                domains.append("B03")
        elif not domains and directions:
            general = (has("method") and has("task") and not "hyperspectral" in hit
                       and not re.search("using|based on|application|基于",title))
            domains = ["B01" if general else "B00"]
        if has("transfer") and (has("method") or has("task")) and "B04" not in domains:
            domains = [d for d in domains if d!="B00"]+["B05"]
        if "B03" not in domains:
            topics = [t for t in topics if t not in ("T10","T12")]
    return {"directions": directions, "domains": domains, "keywords": hit, "topics": topics,
            "queries": queries, "mentions": {k: [word for word in r["watchlist"][k]
            if contains(text, word)] for k in ("models", "datasets")}}


def discovery(item, rules):
    """Additional recall lanes only. A match never confers admission."""
    title=normalized(item["title"])
    visual=bool(re.search(r"\b(visual|image|vision|multimodal|scene|video|spatial|pixel|vit|vlm|satellite|radiology|robot)\w*\b",title))
    guard=bool(re.search(r"\b(cognitive psychology|investment|cryptocurrency|stock market|food quality|chemical analysis|eye care|future vision|speech segmentation|customer segmentation)\b",title))
    if guard:
        return {}
    found={}
    for field,terms in rules["keywords"]["discovery"].items():
        for term in terms:
            if not contains(title,term):
                continue
            if field=="A09" and not visual:
                continue
            if field=="A03" and not visual and not re.search(r"world model|action conditioned|latent dynamics|jepa",title):
                continue
            if field=="B03" and not re.search(r"remote sensing|earth observation|geospat|satellite|land cover|aerial|airborne|地球|遥感",title):
                continue
            found[field]=term
            break
    if visual:
        for name in rules["watchlist"]["models"]:
            if contains(title,name) and (name not in ("CLIP","Clay","DINO") or name in item["title"]):
                found["model"]=name
                break
    return found


def news_category(item, r):
    text = normalized(item["title"] + " " + (item.get("abstract") or ""))
    return next((name for name, words in r["keywords"]["news"].items()
                 if any(contains(text, word) for word in words)), None)
