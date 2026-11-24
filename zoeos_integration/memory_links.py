"""Owner-selected retrieval links between existing durable notes, not factual edges."""
import re
from collections import Counter
from copy import deepcopy

MAX_LINKS = 128
MAX_DEGREE = 8
IDENTIFIER = re.compile(r'[0-9a-f]{32}')


def validate(links):
    if not isinstance(links, list) or len(links) > MAX_LINKS:
        raise ValueError('invalid_memory_links')
    seen = set()
    degrees = Counter()
    for pair in links:
        if (not isinstance(pair, list) or len(pair) != 2
                or any(not isinstance(x, str) or not IDENTIFIER.fullmatch(x) for x in pair)
                or pair[0] >= pair[1] or tuple(pair) in seen):
            raise ValueError('invalid_memory_link')
        seen.add(tuple(pair))
        degrees.update(pair)
    if any(n > MAX_DEGREE for n in degrees.values()):
        raise ValueError('memory_link_degree_limit')


def active(links, facts):
    validate(links)
    ids = {r['id'] for r in facts}
    return [pair.copy() for pair in links if all(i in ids for i in pair)]


def command(links, facts, action, argument):
    rows = active(links, facts)
    if action == 'links' and not argument:
        return rows, '\n'.join(' <-> '.join(pair) for pair in rows) or 'No active memory links.'
    fields = argument.split()
    if action not in ('link', 'unlink') or len(fields) != 3 or fields[2] != 'CONFIRM':
        raise ValueError('explicit_link_confirmation_required')
    pair = sorted(fields[:2])
    ids = {r['id'] for r in facts}
    if pair[0] == pair[1] or any(i not in ids for i in pair):
        raise ValueError('link_requires_two_active_facts')
    if action == 'link':
        if pair not in rows:
            rows.append(pair)
        validate(rows)
        return rows, 'Memory retrieval link saved. No relationship or fact verified.'
    if pair in rows:
        rows.remove(pair)
    return rows, 'Memory retrieval link removed.'


def expand(links, facts, seeds, *, limit=6):
    """Only append up to two one-hop neighbours, without displacing direct results."""
    if type(limit) is not int or not 1 <= limit <= 24:
        raise ValueError('invalid_limit')
    rows = {r['id']: r for r in facts}
    # Stale or changed records cannot seed expansion or be returned here.
    result = []
    used = set()
    for record in seeds:
        key = record.get('id')
        if key in rows and rows[key] == record and key not in used:
            result.append(deepcopy(record))
            used.add(key)
        if len(result) == limit:
            return result
    seed_ids = tuple(r['id'] for r in result)
    candidates = {}
    for a, b in active(links, facts):
        for source, target in ((a, b), (b, a)):
            if source in seed_ids and target not in used:
                candidates.setdefault(target, set()).add(source)
    ranked = sorted(candidates, key=lambda k: (-len(candidates[k]), -rows[k]['last'], k))
    for key in ranked[:min(2, limit-len(result))]:
        row = deepcopy(rows[key])
        row['retrieval'] = 'owner_linked_note'
        result.append(row)
    return result
