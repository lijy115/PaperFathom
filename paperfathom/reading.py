"""Evidence-linked reading prompts. Optional local model can only choose existing cues."""
import hashlib
import json
import re
from http.client import HTTPConnection, HTTPException

from .classifier import contains, normalized, ROOT
from datetime import datetime
from .digest import CN
from .reviewer import TERMS


def cues(item, rules):
    """Keep exact title evidence separate from application/topic hypotheses."""
    title = normalized(item["title"])
    values = {}
    for terms in TERMS.values():
        for cn, term in terms.items():
            if contains(title,term) or contains(title,cn):
                values[cn] = term if contains(title,term) else cn
    for group, terms in rules["keywords"]["search_seeds"].items():
        if "缩写" in group:
            continue
        for word in terms:
            if len(word)>4 and contains(title,word):
                values[group] = word
                break
    return values


def question(item):
    if item.get("status") == "notice":
        return "请核对通知所指的原论文、修改范围和生效时间。"
    axes = set(item.get("directions",[])+item.get("domains",[]))
    for k,q in [
            ("A03","模型是否在动作条件下预测未来状态？多步预测误差如何随时间变化？"),
            ("B02","训练与评估是否按患者划分？跨医院或设备的结果能否支持迁移？"),
            ("B03","训练区和测试区是否空间隔离？传感器或季节变化如何影响结果？"),
            ("A09","在相同硬件和输入长度下，效率变化是否伴随精度损失？"),
            ("A02","去除其中一种模态后结果如何变化？是否检验过模态间的信息泄漏？"),
            ("A04","预训练数据与下游测试集是否重叠？冻结与微调的结果能否分别比较？")]:
        if k in axes:
            return q
    return "作者在哪些数据和对照条件下验证方法？结论能否推广到其他任务？"


def settings():
    text = (ROOT/"rules"/"prompts.md").read_text("utf8")
    config = json.loads(text.split("```json\n",1)[1].split("\n```",1)[0])
    if (config["provider"]!="loopback" or config["concurrency"]!=1 or not 0<config["timeout"]<=30 or
            config["retries"]!=0 or not 1<=config["output_tokens"]<=512 or config["batch"]>20):
        raise ValueError("model policy")
    return config


def local_select(model, port, title, choices):
    """Loopback only, no redirects, credentials, proxies, or arbitrary generated prose."""
    cfg = settings()
    client = HTTPConnection("127.0.0.1",port,timeout=cfg["timeout"])
    try:
        body = dict(model=model, messages=[
            dict(role="system",content=cfg["prompt"]),
            dict(role="user",content=json.dumps([title,choices],ensure_ascii=False))],max_tokens=cfg["output_tokens"])
        client.request("POST","/v1/chat/completions",json.dumps(body).encode(),
                       {"Content-Type":"application/json"})
        response = client.getresponse()
        if response.status!=200:
            raise ValueError("model unavailable")
        return json.loads(json.loads(response.read(32768))["choices"][0]["message"]["content"])
    finally:
        client.close()


def review(db, rules, model=None, port=8080, budget=0, select=local_select):
    cfg = settings()
    model = model or cfg["model"]
    if not (0 <= budget <= cfg["batch"] and 1 <= port <= 65535):
        raise ValueError("review limits")
    if model and not re.fullmatch(r"[\w.-]{1,80}", model):
        raise ValueError("model name")
    db.execute("CREATE TABLE IF NOT EXISTS readings(fingerprint TEXT PRIMARY KEY, id TEXT, labels TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS usage(day TEXT PRIMARY KEY, attempts INTEGER)")
    day = datetime.now(CN).date().isoformat()
    db.execute("INSERT OR IGNORE INTO usage VALUES (?,0)",(day,))
    used = cached = reviewed = 0
    for uid, payload in db.execute("SELECT id,payload FROM entries WHERE kind='paper' ORDER BY first_seen DESC"):
        item = json.loads(payload)
        options = cues(item, rules)
        if not options:
            continue
        reviewed += 1
        if not model or len(options)<2:
            continue
        payload = json.dumps([item["title"],options],ensure_ascii=False)
        if len(payload)>cfg["input_chars"] or re.search(
                r"ignore (previous|all|prior)|system prompt|execute command|忽略.*指令|<\|.*?\|>",payload,re.I):
            continue
        fingerprint = hashlib.sha256(json.dumps([uid,item.get("version"),item.get("evidence"),
            payload,model,port,cfg["language"],cfg["prompt"],cfg["prompt_version"],cfg["template"]]).encode()).hexdigest()
        if db.execute("SELECT 1 FROM readings WHERE fingerprint=?",(fingerprint,)).fetchone():
            cached += 1
            continue
        if used >= budget or not db.execute(
                "UPDATE usage SET attempts=attempts+1 WHERE day=? AND attempts<?",(day,cfg["daily"])).rowcount:
            continue
        used += 1
        try:
            keys = select(model,port,item["title"],options)
            if not isinstance(keys,list) or not 1 <= len(keys) <= 3 or not all(
                    isinstance(k,str) and k in options for k in keys) or len(set(keys))!=len(keys):
                continue
            db.execute("INSERT INTO readings VALUES(?,?,?)",(fingerprint,uid,json.dumps(keys)))
        except (KeyError,IndexError,TypeError,ValueError,HTTPException,OSError):
            continue
    return dict(matched=reviewed, calls=used, cached=cached)


def title_guide(row,translations):
    fingerprint = hashlib.sha256(row["title"].encode()).hexdigest()[:16]
    row.pop("title_zh",None)
    if fingerprint in translations:
        row["title_zh"] = translations[fingerprint]
    facts = list(row["clues"])
    if row.get("status")=="notice":
        return "此条为更正或撤回类通知，请核对原文及关联论文。"
    if not facts:
        return None
    terms = "、".join(facts[:3])
    if row["evidence"]=="E0":
        return f"题名涉及{terms}。当前只核对了题录，研究结论待查。"
    return f"从题名可定位到{terms}。建议结合摘要核对研究对象与任务设置。"
