"""A report can join an event only through a supplied canonical evidence chain."""
from datetime import datetime
from .catalog import digest


def instant(stamp):
    from datetime import timezone
    date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return date if date.tzinfo else date.replace(tzinfo=timezone.utc)


def attention(age, window, chains, progress=0, evidence=1, weights=None):
    if age < 0 or age > window or not chains or not evidence:
        return None
    weights = weights or dict(recency=40, independent=30, progress=20,evidence=10)
    return round(weights["recency"]*2**(-2*age/window)+weights["independent"]*min(1,chains/3)
                 +weights["progress"]*progress+weights["evidence"]*evidence, 2)


def group(reports, stamp, policy=None):
    policy = policy or {"windows":[24,72,168,720]}
    buckets = {}
    for x in reports:
        key = x.get("event_key") or x["url"]
        buckets.setdefault(key, []).append(x)
    for key, entries in buckets.items():
        entries.sort(key=lambda x:(x["published_at"],x["id"]))
        origins = {x.get("origin") or x["url"] for x in entries}
        advances = [x for x in entries if x.get("progress") and x.get("verified")]
        last = (advances or entries[:1])[-1]
        hours = (instant(stamp)-instant(last["published_at"])).total_seconds()/3600
        disputed = any(x.get("disputed") or x.get("withdrawn") for x in entries)
        record = dict(event="event-"+digest(key), reports=[x["id"] for x in entries],
                      chains=len(origins), event_at=last["published_at"], progress=bool(advances))
        heat = {}
        for w in policy["windows"]:
            independent = {x.get("origin") or x["url"] for x in entries if
                           0 <= (instant(stamp)-instant(x["published_at"])).total_seconds() <= w*3600}
            heat[str(w)] = None if disputed else attention(hours, w, len(independent),
                                                         last.get("progress",0) if advances else 0,
                                                         weights=policy.get("weights"))
        for x in entries:
            x.update(record, heat=heat)
            history = x.get("heat_history",{})
            if any(value is not None for value in heat.values()):
                history[stamp[:10]] = heat
            x["heat_history"] = {k:history[k] for k in sorted(history)[-31:]}
    return reports
