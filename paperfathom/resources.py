"""Bounded anonymous lookups of repository facts. Never imply official status."""
import json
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
        except (OSError, ValueError, KeyError, TypeError) as exc:
            counts["failed"] += 1
            if isinstance(exc, HTTPError) and exc.code in (403,429):
                break
            continue
        counts["checked"] += 1
        for uid, row in groups[slug]:
            row["repo_info"] = info
            if "_restored" in row:
                row["_restored"]["repo_info"] = info
            db.execute("UPDATE entries SET payload=? WHERE id=?",(json.dumps(row),uid))
    return counts
