"""Explicitly confirmed vocabulary, separate from recognised speech and dialogue."""
import math
import re
from copy import deepcopy

DAY = 86400
MAX_TERMS = 32
TERM = re.compile(r"[A-Za-z][A-Za-z0-9 '\-]{0,39}", re.ASCII)
CONTROL = re.compile(r"\b(?:send|hey|hi|password|passcode|token|secret|api key|private key|seed phrase)\b", re.I)


def term_key(term):
    if not isinstance(term, str) or not TERM.fullmatch(term) or len(term.split()) > 4 or CONTROL.search(term):
        raise ValueError("invalid_vocabulary_term")
    return " ".join(term.lower().split())


def validate(state):
    if not isinstance(state, dict) or len(state) > MAX_TERMS:
        raise ValueError("invalid_vocabulary_store")
    for key, row in state.items():
        if not isinstance(row, dict) or set(row) != {"term", "count", "days", "last", "tier", "expires"}:
            raise ValueError("invalid_vocabulary_record")
        if term_key(row['term']) != key or type(row['count']) is not int or not 1 <= row['count'] <= 1000:
            raise ValueError("invalid_vocabulary_record")
        days = row['days']
        if not isinstance(days, list) or not 1 <= len(days) <= min(30, row['count']) or any(type(d) is not int for d in days) or days != sorted(set(days)):
            raise ValueError("invalid_vocabulary_days")
        last = row['last']
        if type(last) not in (int, float) or not math.isfinite(last) or days[-1] != int(last // DAY):
            raise ValueError("invalid_vocabulary_time")
        tier, expires = row['tier'], row['expires']
        if tier not in ('candidate', 'long', 'permanent'):
            raise ValueError("invalid_vocabulary_tier")
        if tier == 'long' and (row['count'] < 3 or len(days) < 2):
            raise ValueError("unconfirmed_long_vocabulary")
        if tier == 'permanent':
            if expires is not None:
                raise ValueError("invalid_vocabulary_expiry")
        elif type(expires) not in (int, float) or not math.isfinite(expires) or expires != last + (180 if tier == 'long' else 30)*DAY:
            raise ValueError("invalid_vocabulary_expiry")


def active(state, now):
    validate(state)
    return deepcopy({k:r for k,r in state.items() if r['expires'] is None or r['expires'] > now})


def confirmed_terms(state, now):
    rows = active(state, now)
    ranked = sorted((r for r in rows.values() if r['tier'] != 'candidate'),
                    key=lambda r:(r['tier'] != 'permanent', -r['count'], -r['last'], r['term'].lower()))
    return [r['term'] for r in ranked[:6]]


def command(state, text, now, safe):
    rows = active(state, now)
    parts = text.split(maxsplit=2)
    action = parts[1].lower() if len(parts)>1 else 'list'
    arg = parts[2].strip() if len(parts)>2 else ''
    if action == 'list' and not arg:
        return rows, '\n'.join(f"{r['term']} [{r['tier']}; {r['count']} confirmations]" for r in rows.values()) or 'No saved vocabulary.'
    if action not in ('confirm', 'pin', 'forget') or not arg:
        return rows, 'Use /vocab confirm TERM, /vocab list, /vocab pin TERM CONFIRM, or /vocab forget TERM CONFIRM.'
    if action in ('pin', 'forget'):
        if not arg.endswith(' CONFIRM'):
            raise ValueError('explicit_confirmation_required')
        arg = arg[:-8].strip()
    key = term_key(arg)
    if not safe(arg):
        raise ValueError('invalid_vocabulary_term')
    old = rows.get(key)
    if action == 'forget':
        if old is None:
            return rows, 'Vocabulary term not found.'
        del rows[key]
        return rows, 'Vocabulary term removed.'
    if action == 'pin':
        if old is None:
            raise ValueError('confirm_term_first')
        old.update(tier='permanent', expires=None)
        return rows, 'Vocabulary term pinned.'
    if old is None:
        if len(rows) >= MAX_TERMS:
            raise ValueError('vocabulary_capacity_reached')
        old = rows[key] = {'term':arg, 'count':1, 'days':[int(now//DAY)], 'last':now, 'tier':'candidate', 'expires':now+30*DAY}
    elif now - old['last'] >= 600:
        old['count'] = min(1000, old['count']+1)
        old['last'] = now
        old['days'] = sorted(set(old['days']+[int(now//DAY)]))[-30:]
        if old['tier'] != 'permanent':
            if old['count'] >= 3 and len(old['days']) >= 2:
                old['tier'] = 'long'
            old['expires'] = now + (180 if old['tier']=='long' else 30)*DAY
    validate(rows)
    return rows, f"Vocabulary: {old['term']} ({old['tier']}, {old['count']} confirmations)."
