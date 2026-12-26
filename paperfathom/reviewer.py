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
    "类型": {"综述":"survey","文献回顾":"review","基准":"benchmark","数据集":"dataset"},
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
    row["status"] = ("published" if row.get("published_at") and venue and venue != "arxiv"
                     and (raw.get("type") in ("journal-article","proceedings-article")
                          or row.get("pmid") or row.get("venue_code")) else
                     "preprint" if row.get("arxiv_id") or raw.get("type") == "posted-content" else "unknown")
    if re.match(r"^(retraction|withdrawn|correction|erratum|corrigendum)\b", title):
        row.update(status="notice", focus=False)
