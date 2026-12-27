"""Public annotations are computed separately from the immutable retrieval labels."""
import re
from .classifier import normalized, contains


def academic(evidence, reviews, rules):
    policy = rules["scoring"]
    weights = policy["academic"]
    gate = policy["eligibility"]
    if evidence not in ("E2", "E3", "E4") or len(reviews) < gate["independent_reviews"]:
        return None, "U"
    scores = []
    for review in reviews:
        if set(review) != set(weights) or not all(type(x) in (int, float) and 0 <= x <= 5
                                                 for x in review.values()):
            return None, "U"
        scores.append(sum(weights[k]*review[k] for k in weights))
    result = sum(scores)/len(scores)
    if max(scores)-min(scores) >= gate["review_gap"]:
        return None, "U"
    return result, next(k for k, v in policy["bands"].items() if result >= v)


TERMS = {
    "任务": {"检测":"object detection", "分割":"segmentation", "配准":"registration",
           "分类":"classification", "重建":"reconstruction", "预测":"prediction",
           "检索":"retrieval", "生成":"generation", "理解":"understanding", "跟踪":"tracking"},
    "模态": {"CT":"CT", "MRI":"MRI", "视频":"video", "文本":"text", "RGB":"RGB", "点云":"point cloud",
           "病理":"pathology", "高光谱":"hyperspectral", "多光谱":"multispectral", "超声":"ultrasound", "SAR":"SAR"},
    "架构": {k:k for k in ["CNN","Transformer","ViT","U-Net","MoE","SSM","VAE"]},
    "学习": {"自监督":"self supervised","零样本":"zero shot","少样本":"few shot",
           "对比学习":"contrastive learning","强化学习":"reinforcement learning"},
    "机制": {"注意力":"attention","扩散":"diffusion","蒸馏":"distillation","对齐":"alignment",
           "视觉令牌压缩":"visual token compression","掩码建模":"masked modeling"},
    "类型": {"综述":"survey","文献回顾":"review","基准":"benchmark","数据集":"dataset","系统":"system"},
    "对象": {"病灶":"lesion","场景":"scene","地表":"land surface","器官":"organ","智能体":"agent"}
}


def annotate(raw, row, rules):
    title = normalized(row["title"])
    text = title+" "+normalized(raw.get("abstract"))
    hit = lambda word: contains(text, word)
    directions, domains = list(row["directions"]), list(row["domains"])
    core = [k for k,w in raw.get("keywords", {}).items() if contains(title,w)]
    if "A03" in directions and "world" not in core and not any(map(hit, (
            "latent dynamics","action conditioned","environment simulator","rollout","future states"))):
        directions.remove("A03")
    if "B03" in domains and hit("hyperspectral") and not any(map(hit, (
            "remote sensing","satellite","aerial","earth observation","geospatial","遥感","地球观测",
            "Indian Pines","Pavia University","Salinas"))):
        domains.remove("B03")
    if hit("vision") and not any(map(hit, ("visual","computer vision","image","video","vision transformer",
                                            "vision language","vision foundation model","视觉"))):
        directions = [x for x in directions if x not in ("A01","A04")]
    models = [m for m in raw.get("mentions",{}).get("models",[]) if m != "CLIP"
              or re.search(r"\bCLIP\b",row["title"]+" "+(raw.get("abstract") or "")) and
              any(map(hit,("image text","contrastive","vision language","encoder")))]
    row.update(directions=directions, domains=domains, models=models,
               datasets=raw.get("mentions",{}).get("datasets",[]))
    row["topics"] = [k for k in row["topics"] if (k not in ["T04","T09","T12"] or "A03" in directions)
                     and (k not in ["T10","T12"] or "B03" in domains)]
    row["facets"] = {k: [cn for cn, word in pairs.items() if contains(title, word) or contains(title,cn)]
                     for k,pairs in TERMS.items()}
    row["facets"] = {k:v for k,v in row["facets"].items() if v}
    row["focus"] = bool(directions and row["evidence"] == "E1" and len(core) >= 2 and
                        ("segmentation" not in raw.get("keywords",{}) or "segmentation" in core))
    row["grade"] = "U"
    venue = normalized(row.get("venue"))
    row["venue_code"] = next((code for code, full in rules["watchlist"]["venue_names"].items()
                              if venue in (normalized(full), normalized(code))), None)
    row["issn"] = [k for k in (raw.get("issn") or []) if isinstance(k,str) and re.fullmatch(r"\d{4}-\d{3}[\dX]",k)]
    row["status"] = ("published" if row.get("published_at") and venue and venue != "arxiv"
                     and raw.get("type")!="posted-content" and (raw.get("type") in ("journal-article","proceedings-article")
                          or row.get("pmid") or row.get("venue_code")) else
                     "preprint" if row.get("arxiv_id") or raw.get("type") == "posted-content" else "unknown")
    if re.match(r"^(retraction|withdrawn|correction|erratum|corrigendum)\b", title):
        row.update(status="notice", focus=False)


def refine(row,rules):
    """Conservative title-only pass shared by restored and newly discovered metadata."""
    venue = normalized(row.get("venue"))
    if row.get("status")=="published":
        code = next((k for k,values in rules["watchlist"]["issn"].items()
                     if set(values).intersection(row.get("issn",[]))),None)
        if code:
            row["venue_code"] = code
        if "proceedings" in venue or "conference" in venue or "findings" in venue:
            conf = next((k for k in rules["watchlist"]["conferences"] if contains(venue,k)),None)
            if conf:
                row["venue_code"] = conf
                row["track"] = ("workshop" if contains(venue,"workshop") else "findings"
                                if contains(venue,"findings") else "unspecified")
    title = normalized(row["title"])
    has = lambda *words: any(contains(title,w) for w in words)
    axes,domains = list(row["directions"]), list(row["domains"])
    core = []
    for code,terms in rules["keywords"]["context"].items():
        if has(*terms):
            values = axes if code.startswith("A") else domains
            if code not in values:
                values.append(code)
            if values is axes:
                core.append(code)
    models = set(row["models"])
    if has("MAE") and has("masked autoencoder","masked image modeling","掩码自编码器") and not has("mean absolute error"):
        models.add("MAE")
    if re.search(r"\bSAM\b",row["title"]) and has("segment anything","image segmentation","promptable segmentation"):
        models.add("SAM")
    if has("video clip","movie clip","clip duration","surgical clip"):
        models.discard("CLIP")
    notes = []
    if has("financial","financial markets","cognitive science","human cognition","macroeconomic",
           "microbiome","speaker verification","human posterior parietal cortex","说话人验证","后顶叶皮层") and not has(
            "action conditioned","latent dynamics","robotics","autonomous driving","visual navigation","environment simulator"):
        axes = [x for x in axes if x!="A03"]
        notes.append("peripheral")
    if "peripheral" not in notes and has("bibliometric","spin orbit coupling","microbiome world model","nanopore signals"):
        notes.append("peripheral")
    if has("our vision","a vision for","future vision") and not has("computer vision","visual","vision language","video","image"):
        axes = [x for x in axes if x not in ("A01","A04")]
        notes.append("vision")
    if has("hyperspectral","高光谱") and "B02" in domains and not has(*rules["keywords"]["context"]["B03"]):
        domains = [x for x in domains if x!="B03"]
        notes.append("clinical-spectrum")
    if "B02" in domains and has("foot gesture recognition","hand gesture recognition") and not has(
            "clinical","medical","radiology","patient","rehabilitation","surgical","ultrasound","MRI","CT","医学","康复"):
        domains = [x for x in domains if x!="B02"]
        if not domains and axes:
            domains.append("B01")
    if "B02" in domains and has("segmentation benchmark","downstream segmentation","segmentation as a downstream task"):
        notes.append("auxiliary")
    if "A04" in axes and has("using","via","evaluating","evaluation of","benchmarking","adapting","with","基于"):
        notes.append("application")
    if has("world model","world simulator") and "A03" in axes:
        core.insert(0,"A03")
    if len(domains)>1 and "B01" in domains:
        domains.remove("B01")
    if not axes:
        domains = [k for k in domains if k!="B01"]
    topics = [t for t in row["topics"] if (t not in ("T04","T09","T12") or "A03" in axes)
              and (t not in ("T10","T12") or "B03" in domains)
              and (t not in ("T01","T07","T10") or "A04" in axes)]
    row.update(directions=list(dict.fromkeys([x for x in core if x in axes]+axes)),domains=domains,
               models=sorted(models),topics=topics,cautions=notes,focus=bool(row["focus"] and axes and not notes))
    row["primary"] = next((k for k in core if k in axes),axes[0] if len(axes)==1 else None)

def assessment(row,policy):
    """Partial evidence yields a lower bound, never an imputed full score."""
    values = {}
    clues = list(row.get("clues",{}))
    facets = row.get("facets",{})
    flags = row.get("cautions",[])
    if clues:
        values["title"] = .5 if flags else 1 if row.get("focus") else .75
    if row.get("goal_terms"):
        values["goal"] = .5
    if any(k in facets for k in ["机制","架构","学习"]):
        values["method"] = .75 if "application" not in flags else .5
    if facets.get("任务") or facets.get("对象"):
        values["task"] = .25 if "auxiliary" in flags else .75
    if row.get("venue_code") or row.get("datasets") or row.get("models"):
        values["support"] = .5
    weights = policy["scope"]
    dimensions = {k:values[k]*w if k in values else None for k,w in weights.items()}
    known = sum(x for x in dimensions.values() if x is not None)
    unknown = sum(w for k,w in weights.items() if k not in values)
    kinds = facets.get("类型",[])
    topics = list(row["domains"])+list(row["directions"])
    rubrics = [k for k in kinds+topics if k in policy["checklist"]]
    resources = (["repository"] if row.get("repository") else []) + (["license"] if
        row.get("repo_info",{}).get("license") else [])+sorted({r["kind"] for r in row.get("cards",[])})
    eligible = row.get("status")!="notice" and not flags and row.get("focus") and bool(clues)
    return dict(evidence=row["evidence"],grade="U",academic=None,version=row.get("version"),
                relevance=dimensions,range=[known,known+unknown],rule=policy["version"],
                priority="notice" if row.get("status")=="notice" else "focus" if eligible else "candidate",
                reproducibility=resources,community=None,transfer="hypothesis" if
                len(set(row["domains"]) & {"B02","B03"})==2 else None,
                rubric=rubrics or ["A01"])


def reviewed_score(row,reviews,rules):
    # Full records require attributable, dated, version-specific evidence, independently reviewed.
    identity = [(r.get("reviewer"),r.get("version")) for r in reviews]
    if (not row.get("version") or not reviews or row.get("status")=="notice"
        or len({a for a,b in identity if a and b==row["version"]})!=len(reviews)):
        return None
    for r in reviews:
        if not all(r.get(k) for k in ("date","material","verified","confidence")) or r.get("missing"):
            return None
        if not all(r.get("reasons",{}).get(k) for k in "PIEGT"):
            return None
    result,grade = academic(row["evidence"],[r["scores"] for r in reviews],rules)
    if result is None:
        return None
    if (grade=="S" or any(abs(result-limit)<1 for limit in (55,70,80,90))) and not all(
            r.get("confirmed") for r in reviews):
        return None
    return dict(score=result,grade=grade,reviews=reviews,rule=rules["scoring"]["version"])


def reading_priority(row):
    """Reading triage independent of both media attention and academic scores."""
    a = row.get("ai") or {}
    abstract = a.get("basis")=="abstract"
    concordant = sorted(set(a.get("technical",[])) & set(row["directions"]))
    applied = sorted(set(a.get("application",[])) & set(row["domains"])-{"B01"})
    evidence = [*concordant,*applied]
    if row["status"]=="notice" or row.get("alerts"):
        return 0, "请先核对出版方通知。"
    if row.get("cautions"):
        return 1, row.get("question") or "模型角色或应用范围有待核对。"
    if abstract and evidence and a.get("method") and a.get("reason"):
        return (4 if a.get("experiments") and a.get("findings") and (row.get("focus") or applied) else 3), a["reason"]
    if not row.get("directions"):
        return 0, "主题与当前追踪范围的关联尚不明确。"
    terms = list(row.get("clues",{}).values())[:2]
    if not terms:
        terms = list(row.get("models",[]))[:2]
    if terms:
        return (2 if row.get("focus") or concordant else 1), "题名线索 · "+" / ".join(terms)
    return 1, row.get("question") or "当前仅有题名线索，方法和实验有待核对。"


def transfer_question(row):
    """Conditional research questions, never used for application counts or scores."""
    a=row.get("ai") or {}
    if row.get("level",0)<3 or a.get("basis")!="abstract" or not a.get("method") or row.get("alerts"):
        return None
    if a.get("transfer"):
        return {"kind":"model","question":a["transfer"]}
    text = normalized(row["title"])
    conditions = [
        (r"token (compression|pruning|merging)", "B03",
         "若压缩准则能区分背景与小目标，能否减少高分辨率遥感影像的计算量？应在同一算力预算下分目标尺度验证召回率，特别检查小目标丢失。"),
        (r"world model|world simulator", "B03",
         "若状态变化可由历史观测约束，能否用于地表时序预测？须按地区和年份划分，分离云遮与真实变化并检查多步漂移。"),
        (r"self supervised|contrastive learning", "B02",
         "若预训练保留微小病灶纹理，能否减少医学分割所需标注？需按患者和中心隔离验证，并检查增强是否抹去病灶。"),
        (r"vision language|multimodal", "B02",
         "若图文对齐能定位局部结构，能否帮助三维影像与报告配对？须按患者拆分，单独核验否定描述与跨切片定位。"),
        (r"foundation model|visual representation", "B02",
         "若特征在相邻切片间保持一致，能否迁移到三维影像？需与逐切片基线比较，并检验不同扫描协议下的偏差。"),
        (r"segmentation", "B03",
         "若分割机制能保持细长边界，能否迁移到遥感地物分割？可按地理区域隔离训练与测试，并考察分辨率变化下的边界误差。")]
    for pattern,target,question in conditions:
        if target not in row["domains"]+a["application"] and re.search(pattern,text):
            return {"kind":"rule","question":question}
    return None
