"""Bounded chronological merge of live messages and retained dialogue pairs."""
from datetime import datetime

MAX_MESSAGES = 96
MAX_SAVED = 24
MATCH_SECONDS = 2


def _time(value):
    try:
        at = datetime.fromisoformat(value)
        return at.timestamp() if at.tzinfo is not None else None
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _valid(at, now, ttl):
    return type(at) in (int, float) and now-ttl < at <= now


def merge_history(messages, saved, *, now, ttl, limit=22):
    """Merge completed dialogue, preserving intentional repetitions.

    Caller owns consent, locking, attachment isolation and pending-message handling.
    Saved pairs have completion timestamps, not individual speech timestamps.
    Legacy live copies have no stored turn ID; match whole pairs one-to-one
    within a small completion-time tolerance, not individual utterances.
    """
    if type(limit) is not int or not 1 <= limit <= 23:
        raise ValueError('invalid_history_limit')
    live = []
    for index, message in enumerate(messages[-MAX_MESSAGES:]):
        if message.attachments:
            raise ValueError('attachment_history_not_mergeable')
        at = _time(message.at)
        role = message.role
        if _valid(at, now, ttl) and role in ('user','zoe','assistant') and isinstance(message.content,str):
            live.append((at, index, {'role':'user' if role=='user' else 'assistant','content':message.content}))
    # Use adjacency in the original live sequence; never bridge a dropped row.
    pairs = []
    for a,b in zip(live,live[1:]):
        if a[1]+1==b[1] and a[2]['role']=='user' and b[2]['role']=='assistant' and a[0]<=b[0]:
            pairs.append((b[0], a[2]['content'], b[2]['content']))
    seen = set()
    used = set()
    retained = []
    for index, row in enumerate(saved[-MAX_SAVED:]):
        if not isinstance(row,dict):
            continue
        key, at = row.get('id'), row.get('at')
        user, assistant = row.get('user'),row.get('assistant')
        if (not isinstance(key,str) or not key or key in seen or not _valid(at,now,ttl)
                or type(row.get('expires')) not in (int,float) or not row['expires']>now
                or not isinstance(user,str) or not isinstance(assistant,str)):
            continue
        seen.add(key)
        matches = [(abs(at-p[0]),i) for i,p in enumerate(pairs) if i not in used
                   and p[1:]==(user,assistant) and abs(at-p[0])<=MATCH_SECONDS]
        if matches:
            used.add(min(matches)[1])
            continue
        retained.extend([(at,0,index*2,{'role':'user','content':user}),
                         (at,0,index*2+1,{'role':'assistant','content':assistant})])
    ordered = retained+[(at,1,index,row) for at,index,row in live]
    ordered.sort(key=lambda item:item[:3])
    return [row for _,_,_,row in ordered[-limit:]]
