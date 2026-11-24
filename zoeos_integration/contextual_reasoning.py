"""Bounded objective evidence for model reasoning; not a planner or executor."""
import re
from .goal_memory import report, IDENTIFIER
from .working_memory import validated_context, CONTINUATION
from .conversation_memory import safe

TOKEN = re.compile(r'[a-z0-9][a-z0-9_-]*', re.I | re.ASCII)
DIAGNOSTIC = re.compile(r'[a-zA-Z0-9_.-]{1,64}(?:/[a-zA-Z0-9_.-]{1,64})?')
STATES = {'ready_for_review', 'waiting', 'owner_completed', 'owner_cancelled'}


def tokens(text):
    return TOKEN.findall(text.lower())


def select(goals, query, focus=None, experience=None):
    if not isinstance(query, str) or not 0 < len(query) <= 4000 or query.lstrip().startswith('/'):
        return None
    focus = validated_context(focus, safe) if CONTINUATION.fullmatch(query.strip()) else None
    search = tokens(focus['title'] if focus else query)
    if focus:
        search.append(focus['id'])
    if not search:
        return None
    phrase = ' ' + ' '.join(search) + ' '
    selected = []
    for row in report(goals)['goals']:
        title = tokens(row['title'])
        if not safe(row['title']):
            continue
        if row['id'] in search or (len(title) >= 2 and ' '+' '.join(title)+' ' in phrase):
            selected.append({k:row[k] for k in ('id','title','priority','state','waiting_for')})
        if len(selected) == 4:
            break
    if not selected:
        return None
    hints = []
    if isinstance(experience, list):
        for item in experience[:12]:
            if not isinstance(item,dict):
                continue
            key, kind, count = item.get('key'), item.get('kind'), item.get('count')
            if (isinstance(key,str) and DIAGNOSTIC.fullmatch(key) and key.split('/')[0].lower() in search
                    and kind in ('recent_recurring_issue','recent_reported_success')
                    and type(count) is int and 2 <= count <= 20000):
                hint = {'key':key,'kind':kind,'count':count}
                if hint not in hints:
                    hints.append(hint)
            if len(hints) == 4:
                break
    return {'objectives':selected, 'diagnostics':hints}


def validated(packet):
    """Recheck the bounded evidence at the model boundary."""
    if not isinstance(packet,dict) or set(packet) != {'objectives','diagnostics'}:
        return None
    rows, hints = packet['objectives'], packet['diagnostics']
    if not isinstance(rows,list) or not 1 <= len(rows) <= 4 or not isinstance(hints,list) or len(hints)>4:
        return None
    clean = []
    for r in rows:
        if (not isinstance(r,dict) or set(r)!={'id','title','priority','state','waiting_for'}
                or not isinstance(r['id'],str) or not IDENTIFIER.fullmatch(r['id'])
                or not safe(r['title']) or len(r['title'])>240
                or type(r['priority']) is not int or not 1<=r['priority']<=5
                or not isinstance(r['state'],str) or r['state'] not in STATES
                or not isinstance(r['waiting_for'],list) or len(r['waiting_for'])>8
                or any(not isinstance(k,str) or not IDENTIFIER.fullmatch(k) for k in r['waiting_for'])):
            return None
        clean.append({**r,'waiting_for':list(r['waiting_for'])})
    result = []
    for h in hints:
        if (not isinstance(h,dict) or set(h)!={'key','kind','count'} or not isinstance(h['key'],str)
                or not DIAGNOSTIC.fullmatch(h['key']) or h['kind'] not in ('recent_recurring_issue','recent_reported_success')
                or type(h['count']) is not int or not 2<=h['count']<=20000):
            return None
        result.append(dict(h))
    return {'objectives':clean,'diagnostics':result}
