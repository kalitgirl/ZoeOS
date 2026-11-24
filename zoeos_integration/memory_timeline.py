"""Chronology of retained dialogue, not inferred real-world event dates."""
import math
from datetime import datetime, timezone
from .conversation_memory import words


def timeline(memory, query="", *, since=None, until=None, limit=24, newest_first=False):
    if not isinstance(query, str) or len(query)>4000:
        raise ValueError("invalid_query")
    if type(limit) is not int or not 1 <= limit <= 96:
        raise ValueError("invalid_limit")
    for bound in (since, until):
        if bound is not None and (type(bound) not in (int,float) or not math.isfinite(bound)):
            raise ValueError("invalid_time_bound")
    if since is not None and until is not None and since >= until:
        raise ValueError("invalid_time_range")
    seeds = words(query)
    if query.strip() and not seeds:
        return []
    results = []
    for turn in memory.inventory()["turns"]:
        at = turn["at"]
        if type(at) not in (int,float) or not math.isfinite(at):
            continue
        if since is not None and at < since:
            continue
        if until is not None and at >= until:
            continue
        if seeds and not seeds.intersection(words(turn["user"]+" "+turn["assistant"])):
            continue
        try:
            timestamp = datetime.fromtimestamp(at, timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError):
            continue
        results.append({"id":turn["id"],"at":at,"timestamp":timestamp,
                        "user":turn["user"],"assistant":turn["assistant"],
                        "source":"retained_conversation"})
    results.sort(key=lambda r:(r["at"],r["id"]), reverse=newest_first)
    return results[:limit]
