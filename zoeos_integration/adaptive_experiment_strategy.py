"""Advisory candidate triage from retained, unverified paired comparisons."""
import json
from .controlled_experiment import SHA, REV, _matches, _read
from .experiment_history import validate

MAX_CANDIDATES = 16
NEXT_CHECK = {
    'prior_failure': 'Investigate prior failures before retrying; consider a different reviewed candidate.',
    'incomplete_history': 'Resolve skipped or errored cases before drawing conclusions.',
    'criteria_previously_reported': 'Independently reproduce the reported result under a pinned protocol.',
    'no_retained_comparison': 'Establish a controlled baseline comparison; absence of history is not evidence of quality.',
}
ORDER = ('criteria_previously_reported', 'no_retained_comparison', 'incomplete_history', 'prior_failure')


def triage(memory, *, suite, baseline, candidates):
    if not _matches(SHA,suite) or not _matches(REV,baseline):
        raise ValueError('invalid_strategy_scope')
    if (not isinstance(candidates,list) or not 1<=len(candidates)<=MAX_CANDIDATES
            or any(not _matches(REV,c) or c==baseline for c in candidates)
            or len(set(candidates))!=len(candidates)):
        raise ValueError('invalid_strategy_candidates')
    history=memory.experiment_report(suite=suite,baseline=baseline)['records']
    validate(history)
    if any(r['suite_sha256']!=suite or r['baseline_revision']!=baseline for r in history):
        raise ValueError('history_scope_mismatch')
    groups={k:[] for k in ORDER}
    for candidate in candidates:
        rows=[r for r in history if r['candidate_revision']==candidate]
        failures=sum(r['state'] in ('regression_detected','threshold_not_met') for r in rows)
        incomplete=sum(r['state']=='incomplete_results' for r in rows)
        met=sum(r['state']=='criteria_met_for_review' for r in rows)
        state=('prior_failure' if failures else 'incomplete_history' if incomplete else
               'criteria_previously_reported' if met else 'no_retained_comparison')
        groups[state].append({'candidate_revision':candidate,'criteria_met_records':met,
            'failed_records':failures,'incomplete_records':incomplete,
            'protocol_sha256s':sorted(r['protocol_sha256'] for r in rows),
            'next_check':NEXT_CHECK[state]})
    return {'schema_version':1,'suite_sha256':suite,'baseline_revision':baseline,
            'groups':groups,'candidate_count':len(candidates),
            'measurements_independently_verified':False,'quality_ranking_established':False,
            'recommended_candidate':None,'execution_authorized':False,'promotion_authorized':False,
            'advisory_only':True}


def main(argv=None):
    import argparse
    from pathlib import Path
    from .conversation_memory import Memory
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--memory-dir',required=True)
    parser.add_argument('--candidates',required=True,help='JSON object with suite, baseline and candidates')
    args=parser.parse_args(argv)
    try:
        root=Path(args.memory_dir).expanduser()
        if not (root/'conversation_memory.json').is_file():
            raise ValueError('existing_memory_required')
        with open(args.candidates,'rb') as handle:
            raw=handle.read(8193)
        if len(raw)>8192:
            raise ValueError('strategy_input_too_large')
        request=_read(raw)
        if not isinstance(request,dict) or set(request)!={'suite','baseline','candidates'}:
            raise ValueError('invalid_strategy_request')
        result=triage(Memory(root),**request)
    except (OSError,ValueError) as exc:
        parser.error('invalid or unavailable strategy input')
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
