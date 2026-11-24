"""Chronology of retained dialogue, not inferred real-world event dates."""
import math
from datetime import datetime, timezone
from .conversation_memory import words, proposal, association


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
    return _turns(memory.inventory(), query, since, until, limit, newest_first)


def _turns(snapshot, query, since, until, limit, newest_first):
    seeds = words(query)
    if query.strip() and not seeds:
        return []
    results = []
    for turn in snapshot["turns"]:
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


def episode_report(memory, query="", *, days=1, limit=12):
    """One retained snapshot; timestamps denote observations, never event dates."""
    if type(days) is not int or not 1 <= days <= 180:
        raise ValueError('invalid_days')
    if not isinstance(query,str) or len(query)>4000:
        raise ValueError('invalid_query')
    if type(limit) is not int or not 1 <= limit <= 24:
        raise ValueError('invalid_limit')
    now = memory.clock()
    if type(now) not in (int,float) or not math.isfinite(now):
        raise ValueError('invalid_clock')
    since = now - days*86400
    snapshot = memory.inventory()
    seeds = words(query)
    def matches(text):
        return not query.strip() or bool(seeds & words(text))
    turns = _turns(snapshot, query, since, None, 96, True)
    turns = [r for r in turns if r['at'] <= now]
    facts = []
    for fact in snapshot['facts']:
        if not since <= fact['last'] <= now or not matches(fact['text']):
            continue
        try:
            stamp = datetime.fromtimestamp(fact['last'],timezone.utc).isoformat()
        except (ValueError,OverflowError,OSError):
            continue
        facts.append({'id':fact['id'],'text':fact['text'],'tier':fact['tier'],
                      'at':fact['last'],'timestamp':stamp,'source':'owner_note_last_observed'})
    facts.sort(key=lambda r:(r['at'],r['id']),reverse=True)
    # Only explicit, single-valued preferences with distinct observation times.
    # Current stored values are not reconstructed from older conversation.
    changes = []
    current = {}
    for fact in snapshot['facts']:
        slot = association(fact['text'])
        if slot:
            current.setdefault(slot[0],[]).append(fact)
    for slot, candidates in current.items():
        if len(candidates)!=1:
            continue
        fact=candidates[0]
        if not since <= fact['last'] <= now or not matches(fact['text']):
            continue
        observed=[]
        for turn in snapshot['turns']:
            if not since <= turn['at'] < fact['last']:
                continue
            note=proposal(turn['user'])
            old=association(note[0]) if note else None
            if old and old[0]==slot:
                observed.append((turn['at'],old[1],turn['id']))
        if not observed:
            continue
        latest=max(r[0] for r in observed)
        values={r[1] for r in observed if r[0]==latest}
        new=association(fact['text'])[1]
        if len(values)!=1 or new in values:
            continue
        previous=next(iter(values))
        changes.append({'slot':slot,'previous':previous,'current':new,'previous_at':latest,
                        'current_last_observed':fact['last'],'source':'retained_owner_statements',
                        'verified':False})
    changes.sort(key=lambda r:(-r['current_last_observed'],r['slot']))
    return {'days':days,'since':since,'as_of':now,'turns':turns[:limit],
            'notes':facts[:limit],'preference_changes':changes[:limit],
            'retained_only':True,'truncated':len(turns)>limit or len(facts)>limit or len(changes)>limit}


def timeline_command(memory, argument):
    parts=argument.split(maxsplit=1)
    if parts and (not parts[0].isascii() or not parts[0].isdigit() or len(parts[0])>3):
        raise ValueError('use_timeline_days_optional_topic')
    report=episode_report(memory, parts[1] if len(parts)>1 else '',days=int(parts[0]) if parts else 1,limit=8)
    lines=[f"Retained memory over the last {report['days']} day(s), UTC observation times only. Not a complete history."]
    for r in report['turns']:
        lines.append(f"{r['timestamp']} — You: {r['user'][:250]} | Zoe: {r['assistant'][:250]}")
    for r in report['notes']:
        lines.append(f"Last observed {r['timestamp']} [{r['tier']}] — {r['text'][:500]}")
    for r in report['preference_changes']:
        lines.append(f"Previously reported {r['slot']}: {r['previous']}; current saved value: {r['current']} (not independently verified).")
    if len(lines)==1:
        lines.append('No matching retained observations in this period.')
    if report['truncated']:
        lines.append('Results limited; narrow the topic or date range.')
    return '\n'.join(lines)
