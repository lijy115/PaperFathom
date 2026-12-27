"""Bounded anonymous lookups of repository facts. Never imply official status."""
import json
from http.client import HTTPException
from .digest import local
import re
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from datetime import datetime, timezone
from time import sleep

REPO = re.compile(r"https://github\.com/([a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+)/?")


def fetch_repo(slug):
    if not REPO.fullmatch("https://github.com/"+slug):
        raise ValueError("invalid slug")
    url = "https://api.github.com/repos/"+slug
    request = Request(url, headers={"User-Agent":"PaperFathom", "Accept":"application/vnd.github+json"})
    with urlopen(request, timeout=8) as response:
        info = json.load(response)
    if info["private"] or info["full_name"].lower()!=slug.lower():
        raise ValueError("unverified repository")
    license_id = (info.get("license") or {}).get("spdx_id")
    return dict(license=None if license_id=="NOASSERTION" else license_id, created=info["created_at"],
                pushed=info["pushed_at"], archived=info["archived"],
                checked=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def refresh(db, fetch=fetch_repo, budget=10, pause=sleep):
    groups = {}
    for uid, payload in db.execute("SELECT id,payload FROM entries WHERE kind='paper'"):
        row = json.loads(payload)
        match = REPO.fullmatch(row.get("repository") or "")
        if match:
            groups.setdefault(match[1], []).append((uid,row))
    order = sorted(groups,key=lambda k:groups[k][0][1].get("repo_info",{}).get("checked",""))
    counts = dict(checked=0,failed=0,available=len(order))
    for slug in order[:budget]:
        pause(1.1)
        try:
            info = fetch(slug)
        except (OSError, ValueError, KeyError, TypeError, HTTPException) as exc:
            counts["last_error"] = str(exc.code) if isinstance(exc,HTTPError) else type(exc).__name__
            counts["failed"] += 1
            if isinstance(exc, HTTPError) and exc.code in (403,429):
                break
            continue
        counts["checked"] += 1
        for uid, row in groups[slug]:
            if row.get("repo_info") and info.get("checked") and row["repo_info"].get("license")!=info.get("license"):
                record_resource(row,"license_change",row["repository"],info["checked"])
            row["repo_info"] = info
            row.setdefault("id",uid)
            save_resource(db,row)
    return counts

CARD = re.compile(r"[\w.-]+/[\w.-]+")


def lookup_cards(aid,kind):
    if not re.fullmatch(r"\d{4}\.\d{4,5}",aid) or kind not in ("models","datasets"):
        raise ValueError("invalid resource query")
    request = Request(f"https://huggingface.co/api/{kind}?filter=arxiv:{aid}&limit=3",
                      headers={"User-Agent":"PaperFathom"})
    with urlopen(request,timeout=8) as response:
        rows = json.loads(response.read(500000))
    results = []
    for x in rows:
        tags = x.get("tags",[])
        if x.get("private") is not False or x.get("disabled") or f"arxiv:{aid}" not in tags:
            continue
        if not CARD.fullmatch(x["id"]) or any(part in (".","..") for part in x["id"].split("/")):
            continue
        license_id = next((t[8:] for t in tags if re.fullmatch(r"license:[a-zA-Z0-9._-]+",t)),None)
        url = "https://huggingface.co/" + ("datasets/" if kind=="datasets" else "") + x["id"]
        results.append(dict(kind=kind,url=url,license=license_id,gated=x.get("gated"),
                            updated=x.get("lastModified"),relation="cites"))
    return results


def track_cards(db,fetch=lookup_cards,budget=8,pause=sleep):
    rows = [json.loads(p) for p, in db.execute("SELECT payload FROM entries WHERE kind='paper'")]
    rows = sorted([x for x in rows if x.get("arxiv_id")],
                  key=lambda r:(r.get("cards_checked",""),not r.get("repository"),"hf" not in r["sources"],r["id"]))
    stats = dict(checked=0,failed=0,linked=0)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for row in rows[:budget]:
        try:
            cards = []
            for kind in ("models","datasets"):
                pause(1.25)
                cards.extend(fetch(row["arxiv_id"],kind))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, HTTPException) as exc:
            stats["failed"] += 1
            if isinstance(exc,HTTPError) and exc.code in (401,403,429):
                break
            continue
        stats["checked"] += 1
        stats["linked"] += len(cards)
        old = {c["url"]:c for c in row.get("cards",[])}
        for card in cards:
            if old.get(card["url"]) != card:
                change = "card_update" if card["url"] in old else "card_seen"
                record_resource(row,change,card["url"],now)
            old[card["url"]] = card
        row.update(cards=list(old.values()),cards_checked=now)
        save_resource(db,row)
    return stats


def record_resource(row,kind,url,stamp):
    history = row.setdefault("resource_changes",[])
    history.append(dict(action=kind,url=url,at=stamp))
    if kind in ("license_change","card_update","card_seen"):
        row["last_substantive_update"] = stamp
        row["changed"] = local(stamp)


def save_resource(db,row):
    if "_restored" in row:
        for name in ("repo_info","resource_changes","cards","cards_checked","last_substantive_update","changed"):
            if name in row:
                row["_restored"][name] = row[name]
    db.execute("UPDATE entries SET payload=? WHERE id=?",(json.dumps(row),row["id"]))
