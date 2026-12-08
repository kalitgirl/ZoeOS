"""Testable review hypotheses from retained comparison summaries, not causal findings."""
from .controlled_experiment import SHA, REV, _matches
from .experiment_history import validate

RULES = {
    'regression_detected': (
        'Candidate changes may be disrupting previously passing behaviour.',
        'Recover original pinned case results; isolate each lost baseline pass and compare a single reviewed change.',
        'Repeat the same case set with zero lost baseline passes and both pinned acceptance thresholds met.'),
    'threshold_not_met': (
        'The tested changes may not address the measured capability gap sufficiently.',
        'Recover original case results; inspect unresolved failing cases and propose a narrowly targeted alternative.',
        'Pre-register a new candidate protocol with the same cases and acceptance thresholds; require zero regressions.'),
    'incomplete_results': (
        'The evaluation environment or case execution may be preventing a complete comparison.',
        'Inspect original skipped and errored cases and reproduce their execution with matching inputs and environment.',
        'Complete every pinned baseline and candidate case without errors or skips before assessing improvement.'),
}


def hypothesize(memory, *, suite, baseline):
    if not _matches(SHA, suite) or not _matches(REV, baseline):
        raise ValueError('invalid_hypothesis_scope')
    rows = memory.experiment_report(suite=suite, baseline=baseline)['records']
    validate(rows)
    if any(r['suite_sha256'] != suite or r['baseline_revision'] != baseline for r in rows):
        raise ValueError('history_scope_mismatch')
    proposals = []
    for state, (hypothesis, check, acceptance) in RULES.items():
        matching = [r for r in rows if r['state'] == state]
        candidates = sorted({r['candidate_revision'] for r in matching})
        if len(matching) < 2:
            continue
        proposals.append({'issue': state, 'record_count': len(matching),
                          'candidate_count': len(candidates), 'candidate_revisions': candidates,
                          'scope': 'multiple_candidates' if len(candidates)>1 else 'same_candidate',
                          'protocol_sha256s': sorted(r['protocol_sha256'] for r in matching),
                          'hypothesis': hypothesis, 'next_check': check, 'acceptance': acceptance,
                          'requires_original_results': True, 'approval_required': True})
    proposals.sort(key=lambda r: (-r['candidate_count'], -r['record_count'], r['issue']))
    return {'schema_version': 1, 'suite_sha256': suite, 'baseline_revision': baseline,
            'state': 'hypotheses_for_review' if proposals else 'insufficient_recurring_evidence',
            'proposals': proposals, 'retained_records': len(rows), 'causality_established': False,
            'measurements_independently_verified': False, 'execution_authorized': False,
            'promotion_authorized': False, 'advisory_only': True}


def main(argv=None):
    import argparse
    import json
    from pathlib import Path
    from .conversation_memory import Memory
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('memory-dir', 'suite', 'baseline'):
        parser.add_argument('--'+flag, required=True)
    args = parser.parse_args(argv)
    try:
        root = Path(args.memory_dir).expanduser()
        if not (root/'conversation_memory.json').is_file():
            raise ValueError('existing_memory_required')
        result = hypothesize(Memory(root), suite=args.suite, baseline=args.baseline)
    except (OSError, ValueError):
        parser.error('invalid or unavailable hypothesis input')
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
