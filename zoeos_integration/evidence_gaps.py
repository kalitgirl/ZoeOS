"""Bounded evidence availability checks for ordinary conversation, not fact verification."""
import math
import re
from .contextual_reasoning import validated
from .research_source_review import recommend_checks

DAY = 86400
MAX_AGE = 30 * DAY
FRESH = re.compile(r'\b(?:latest|most recent|up.to.date|as of today|current (?:status|version|price|results?|availability|release))\b', re.I)
RECALL = re.compile(r'^(?:what did (?:we|i|you) (?:say|discuss|talk about|decide)|do you remember|remind me what)\b', re.I)
GAP_GUIDANCE = {
    'current_source_missing': 'No live source was consulted on this ordinary conversation path. Do not imply current verification; recommend checking an appropriate current source.',
    'memory_context_unavailable': 'No retained-memory context was supplied for this request. Do not claim to remember an earlier discussion from absent evidence; use only actual dialogue available or ask for the missing detail.',
    'no_retained_match': 'The supplied retained-memory search has no usable observations. This does not prove that a conversation never occurred.',
    'older_observations_only': 'All usable retrieved observations are at least 30 days old. Their dates are observation times, not proof of when events happened or that information is still current.',
    'owner_reported_objective': 'Objective states are owner reports, not independently verified task results.',
    'unfinished_prerequisite': 'At least one selected objective has an unresolved prerequisite. Do not infer readiness or successful execution.',
}


def _valid_time(value, now):
    return type(value) in (int, float) and 0 <= value <= now


def inspect(query, *, recalled=None, objectives=None, now):
    """Summarise supplied evidence, never retrieve, mutate or execute anything."""
    if (not isinstance(query, str) or not 0 < len(query) <= 4000 or
            type(now) not in (int, float) or not 0 <= now <= 253402300799 or not math.isfinite(now)):
        raise ValueError('invalid_evidence_query_or_clock')
    fresh = bool(FRESH.search(query))
    recall = bool(RECALL.match(query.strip()))
    flags = []
    if fresh:
        flags.append('current_source_missing')
    timestamps = []
    supplied = isinstance(recalled, dict)
    if supplied:
        for field, key, limit in (('facts', 'last', 6), ('turns', 'at', 4)):
            rows = recalled.get(field, [])
            if not isinstance(rows, list):
                continue
            for row in rows[:limit]:
                if not isinstance(row, dict) or not _valid_time(row.get(key), now):
                    continue
                text = row.get('text' if field == 'facts' else 'user')
                if not isinstance(text, str) or not text.strip():
                    continue
                timestamps.append(row[key])
    if recall and not supplied:
        flags.append('memory_context_unavailable')
    elif recall and not timestamps:
        flags.append('no_retained_match')
    if fresh and timestamps and all(now - at >= MAX_AGE for at in timestamps):
        flags.append('older_observations_only')
    packet = validated(objectives)
    if packet:
        flags.append('owner_reported_objective')
        if any(r['state'] == 'waiting' or r['waiting_for'] for r in packet['objectives']):
            flags.append('unfinished_prerequisite')
    return {'status': 'evidence_gaps' if flags else 'no_findings', 'issues': flags,
            'retained_observations': len(timestamps), 'recommended_checks': recommend_checks(flags),
            'current_source_verified': False,
            'factual_accuracy_verified': False, 'execution_authorized': False}


def guidance(report):
    return ' '.join(GAP_GUIDANCE[code] for code in report['issues'] if code in GAP_GUIDANCE)
