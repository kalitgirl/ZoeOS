"""Offline paired-case comparison; supplied results are not independent attestation."""
import hashlib
import json
import re

MAX_BYTES = 1_000_000
MAX_CASES = 1000
ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}')
SHA = re.compile(r'[0-9a-f]{64}')
REV = re.compile(r'[0-9a-f]{40}')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_key')
        result[key] = value
    return result


def _read(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('invalid_input_size')
    try:
        return json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, RecursionError) as exc:
        raise ValueError('invalid_json') from exc


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def protocol(raw):
    p = _read(raw)
    if (not isinstance(p, dict) or set(p) != {'schema_version', 'experiment_id', 'suite_sha256',
            'baseline_revision', 'candidate_revision', 'cases', 'min_gain_bps', 'min_candidate_bps'}
            or type(p['schema_version']) is not int or p['schema_version'] != 1
            or not _matches(ID, p['experiment_id']) or not _matches(SHA, p['suite_sha256'])
            or not _matches(REV, p['baseline_revision']) or not _matches(REV, p['candidate_revision'])
            or p['baseline_revision'] == p['candidate_revision']
            or type(p['min_gain_bps']) is not int or not 1 <= p['min_gain_bps'] <= 10000
            or type(p['min_candidate_bps']) is not int or not 1 <= p['min_candidate_bps'] <= 10000):
        raise ValueError('invalid_protocol')
    cases = p['cases']
    if (not isinstance(cases, list) or not 10 <= len(cases) <= MAX_CASES
            or any(not _matches(ID, x) for x in cases) or len(set(cases)) != len(cases)):
        raise ValueError('invalid_case_list')
    return p


def _results(raw, p, pin, side):
    r = _read(raw)
    if (not isinstance(r, dict) or set(r) != {'schema_version', 'protocol_sha256', 'suite_sha256', 'revision', 'cases'}
            or type(r['schema_version']) is not int or r['schema_version'] != 1
            or r['protocol_sha256'] != pin or r['suite_sha256'] != p['suite_sha256']
            or r['revision'] != p[side + '_revision'] or not isinstance(r['cases'], dict)
            or set(r['cases']) != set(p['cases'])
            or any(not isinstance(x, str) or x not in ('pass', 'fail', 'error', 'skip') for x in r['cases'].values())):
        raise ValueError('invalid_or_unmatched_' + side)
    return r['cases']


def compare(protocol_raw, baseline_raw, candidate_raw, *, expected_protocol_sha256):
    """Compare only exact pinned case sets; never execute or promote anything."""
    p = protocol(protocol_raw)
    pin = hashlib.sha256(protocol_raw).hexdigest()
    if not _matches(SHA, expected_protocol_sha256) or pin != expected_protocol_sha256:
        raise ValueError('protocol_pin_mismatch')
    a = _results(baseline_raw, p, pin, 'baseline')
    b = _results(candidate_raw, p, pin, 'candidate')
    incomplete = [k for k in p['cases'] if a[k] in ('error', 'skip') or b[k] in ('error', 'skip')]
    gains = [k for k in p['cases'] if a[k] == 'fail' and b[k] == 'pass']
    regressions = [k for k in p['cases'] if a[k] == 'pass' and b[k] != 'pass']
    n = len(p['cases'])
    ap = sum(x == 'pass' for x in a.values())
    bp = sum(x == 'pass' for x in b.values())
    # Integer comparisons avoid rounding the preregistered thresholds.
    if incomplete:
        state = 'incomplete_results'
    elif regressions:
        state = 'regression_detected'
    elif (bp-ap)*10000 < p['min_gain_bps']*n or bp*10000 < p['min_candidate_bps']*n:
        state = 'threshold_not_met'
    else:
        state = 'criteria_met_for_review'
    return {'schema_version': 1, 'experiment_id': p['experiment_id'], 'state': state,
            'protocol_sha256': pin, 'suite_sha256': p['suite_sha256'],
            'baseline_revision': p['baseline_revision'], 'candidate_revision': p['candidate_revision'],
            'baseline_sha256': hashlib.sha256(baseline_raw).hexdigest(),
            'candidate_sha256': hashlib.sha256(candidate_raw).hexdigest(),
            'total': n, 'baseline_passed': ap, 'candidate_passed': bp,
            'net_gain_cases': bp-ap, 'gain_bps': round((bp-ap)*10000/n, 2),
            'improved_cases': gains, 'regressed_cases': regressions, 'incomplete_cases': incomplete,
            'min_gain_bps': p['min_gain_bps'], 'min_candidate_bps': p['min_candidate_bps'],
            'measurements_independently_verified': False, 'preregistration_time_verified': False,
            'promotion_authorized': False, 'execution_authorized': False, 'review_required': True}


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('protocol', 'baseline', 'candidate', 'protocol-sha256'):
        parser.add_argument('--' + key, required=True)
    args = parser.parse_args(argv)
    def load(path):
        with open(path, 'rb') as handle:
            return handle.read(MAX_BYTES+1)
    try:
        result = compare(load(args.protocol), load(args.baseline), load(args.candidate),
                         expected_protocol_sha256=args.protocol_sha256)
    except (OSError, ValueError):
        parser.error('invalid or unmatched experiment inputs')
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
