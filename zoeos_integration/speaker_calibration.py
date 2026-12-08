"""Offline calibration of supplied contrastive speaker scores, never authentication."""
import hashlib
import json
import re

CATEGORIES = ('owner', 'zoe', 'other', 'echo', 'noise')
SPLITS = ('calibration', 'heldout')
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')
SHA = re.compile(r'[0-9a-f]{64}')
MAX_BYTES = 2_000_000
MAX_ROWS = 5000
MIN_PER_CELL = 5


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_key')
        result[key] = value
    return result


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _parse(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('invalid_input_size')
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError('invalid_json') from exc
    pins = ('encoder_sha256', 'target_reference_sha256', 'exclusion_reference_sha256')
    if (not isinstance(data, dict) or set(data) != {'schema_version', 'rows', *pins}
            or type(data['schema_version']) is not int or data['schema_version'] != 1
            or any(not _matches(SHA, data[k]) for k in pins)
            or data[pins[1]] == data[pins[2]]):
        raise ValueError('invalid_calibration_context')
    rows = data['rows']
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError('invalid_rows')
    cells = {s: {c: [] for c in CATEGORIES} for s in SPLITS}
    seen = set()
    groups = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'case_id','group_id','split','category','target_score','exclusion_score'}
                or not _matches(ID, row['case_id']) or not _matches(ID, row['group_id'])
                or row['split'] not in SPLITS or row['category'] not in CATEGORIES
                or any(type(row[k]) not in (int,float) or not -1 <= row[k] <= 1
                       for k in ('target_score','exclusion_score'))):
            raise ValueError('invalid_score_row')
        case, group, split = row['case_id'], row['group_id'], row['split']
        if case in seen or groups.get(group, split) != split:
            raise ValueError('duplicate_case_or_split_leakage')
        seen.add(case)
        groups[group] = split
        cells[split][row['category']].append(row)
    if any(len({r['group_id'] for r in rows}) < MIN_PER_CELL
           for split in cells.values() for rows in split.values()):
        raise ValueError('insufficient_distinct_groups_per_cell')
    return data, cells


def _measure(cells, threshold, margin):
    result = {}
    for category, rows in cells.items():
        accepted = sum(r['target_score'] >= threshold and
                       r['target_score'] - r['exclusion_score'] >= margin for r in rows)
        n = len(rows)
        errors = n-accepted if category == 'owner' else accepted
        result[category] = {'total': n, 'accepted': accepted, 'errors': errors,
                            'error_rate': errors/n}
    return result


def _passes(metrics):
    # Fixed conservative exploratory policy; not a calibrated safety claim.
    return (metrics['owner']['errors']*5 <= metrics['owner']['total'] and
            all(metrics[c]['errors'] == 0 for c in CATEGORIES[1:]))


def evaluate(raw):
    data, cells = _parse(raw)
    baseline = {s: _measure(cells[s], .8, .1) for s in SPLITS}
    options = []
    for t in range(50,101,5):
        for m in range(5,51,5):
            scores = _measure(cells['calibration'], t/100, m/100)
            if _passes(scores):
                options.append((scores['owner']['errors'], -t, -m, scores))
    candidate = None
    state = 'no_calibration_candidate'
    if options:
        _, t, m, scores = min(options, key=lambda x:x[:3])
        heldout = _measure(cells['heldout'], -t/100, -m/100)
        state = 'criteria_met_for_review' if _passes(heldout) else 'heldout_criteria_not_met'
        candidate = {'threshold': -t/100, 'margin': -m/100,
                     'calibration': scores, 'heldout': heldout}
    return {'schema_version':1,'state':state,'input_sha256':hashlib.sha256(raw).hexdigest(),
            'context':{k:data[k] for k in ('encoder_sha256','target_reference_sha256','exclusion_reference_sha256')},
            'baseline':baseline,'candidate':candidate,'grid_size':110,
            'policy':{'max_owner_false_rejection_rate':.2,'max_each_negative_false_accepts':0,
                      'min_distinct_groups_per_cell':MIN_PER_CELL},
            'measurements_independently_verified':False,'split_independence_verified':False,
            'authentication':False,'live_configuration_changed':False,'review_required':True}


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scores')
    args = parser.parse_args(argv)
    try:
        with open(args.scores,'rb') as handle:
            result = evaluate(handle.read(MAX_BYTES+1))
    except (OSError,ValueError):
        parser.error('invalid or insufficient speaker calibration evidence')
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
