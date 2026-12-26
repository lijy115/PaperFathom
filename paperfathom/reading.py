"""Evidence-linked reading prompts. Optional local model can only choose existing cues."""
import hashlib
import json
import re
from http.client import HTTPConnection, HTTPException

from .classifier import contains, normalized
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


def local_select(model, port, title, choices):
    """Loopback only, no redirects, credentials, proxies, or arbitrary generated prose."""
    client = HTTPConnection("127.0.0.1",port,timeout=12)
    try:
        body = dict(model=model, messages=[
            dict(role="system",content="Select up to three relevant keys. Return a JSON array of keys only."),
            dict(role="user",content=json.dumps([title,choices],ensure_ascii=False))],max_tokens=100)
        client.request("POST","/v1/chat/completions",json.dumps(body).encode(),
                       {"Content-Type":"application/json"})
        response = client.getresponse()
        if response.status!=200:
            raise ValueError("model unavailable")
        return json.loads(json.loads(response.read(32768))["choices"][0]["message"]["content"])
    finally:
        client.close()


def review(db, rules, model=None, port=8080, budget=0, select=local_select):
    if not (0 <= budget <= 20 and 1 <= port <= 65535):
        raise ValueError("review limits")
    if model and not re.fullmatch(r"[\w.-]{1,80}", model):
        raise ValueError("model name")
    db.execute("CREATE TABLE IF NOT EXISTS readings(fingerprint TEXT PRIMARY KEY, id TEXT, labels TEXT)")
    used = cached = reviewed = 0
    for uid, payload in db.execute("SELECT id,payload FROM entries WHERE kind='paper' ORDER BY first_seen DESC"):
        item = json.loads(payload)
        options = cues(item, rules)
        if not options:
            continue
        reviewed += 1
        if not model or len(options)<2:
            continue
        fingerprint = hashlib.sha256(json.dumps([uid,item["title"],options,model,"1"]).encode()).hexdigest()
        if db.execute("SELECT 1 FROM readings WHERE fingerprint=?",(fingerprint,)).fetchone():
            cached += 1
            continue
        if used >= budget:
            continue
        used += 1
        try:
            keys = select(model,port,item["title"],options)
            if not isinstance(keys,list) or not 1 <= len(keys) <= 3 or not all(
                    isinstance(k,str) and k in options for k in keys):
                continue
            db.execute("INSERT INTO readings VALUES(?,?,?)",(fingerprint,uid,json.dumps(keys)))
        except (KeyError,IndexError,TypeError,ValueError,HTTPException,OSError):
            continue
    return dict(matched=reviewed, calls=used, cached=cached)
