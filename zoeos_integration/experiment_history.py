"""Retained comparison observations, never verified development outcomes."""
from copy import deepcopy
from .controlled_experiment import compare, SHA, REV, ID, _matches, MAX_CASES

TTL = 180 * 86400
MAX_RECORDS = 128
STATES = ('criteria_met_for_review','regression_detected','threshold_not_met','incomplete_results')
HASHES = ('protocol_sha256','suite_sha256','baseline_sha256','candidate_sha256')
FIELDS = set(HASHES) | {'experiment_id','baseline_revision','candidate_revision','state',
                         'total','baseline_passed','candidate_passed','recorded_at'}


def validate(rows):
    if not isinstance(rows,list) or len(rows)>MAX_RECORDS:
        raise ValueError('invalid_experiment_history')
    seen=set()
    for r in rows:
        if (not isinstance(r,dict) or set(r)!=FIELDS
                or any(not _matches(SHA,r[k]) for k in HASHES)
                or not _matches(ID,r['experiment_id'])
                or any(not _matches(REV,r[k]) for k in ('baseline_revision','candidate_revision'))
                or r['baseline_revision']==r['candidate_revision'] or r['state'] not in STATES
                or type(r['total']) is not int or not 10<=r['total']<=MAX_CASES
                or any(type(r[k]) is not int or not 0<=r[k]<=r['total'] for k in ('baseline_passed','candidate_passed'))
                or type(r['recorded_at']) not in (int,float) or not 0<=r['recorded_at']<=253402300799
                or r['protocol_sha256'] in seen):
            raise ValueError('invalid_experiment_record')
        seen.add(r['protocol_sha256'])


def active(rows,now):
    if type(now) not in (int,float) or not 0<=now<=253402300799:
        raise ValueError('invalid_clock')
    validate(rows)
    return deepcopy([r for r in rows if now-TTL<r['recorded_at']<=now])


def record(rows,now,protocol_raw,baseline_raw,candidate_raw,*,expected_protocol_sha256):
    rows=active(rows,now)
    result=compare(protocol_raw,baseline_raw,candidate_raw,expected_protocol_sha256=expected_protocol_sha256)
    item={k:result[k] for k in FIELDS-{'recorded_at'}}
    for old in rows:
        if old['protocol_sha256']==item['protocol_sha256']:
            if {k:old[k] for k in item}!=item:
                raise ValueError('conflicting_protocol_replay')
            return rows,{'state':'already_recorded','comparison_state':old['state'],'verified':False}
    rows.append({**item,'recorded_at':now})
    validate(rows)
    return rows,{'state':'recorded','comparison_state':item['state'],'verified':False}


def report(rows,now,*,suite=None,baseline=None,candidate=None):
    for value,pattern in ((suite,SHA),(baseline,REV),(candidate,REV)):
        if value is not None and not _matches(pattern,value):
            raise ValueError('invalid_history_filter')
    rows=[r for r in active(rows,now) if (suite is None or r['suite_sha256']==suite)
          and (baseline is None or r['baseline_revision']==baseline)
          and (candidate is None or r['candidate_revision']==candidate)]
    failures=sum(r['state'] in ('regression_detected','threshold_not_met') for r in rows)
    return {'records':rows,'criteria_met':sum(r['state']=='criteria_met_for_review' for r in rows),
            'failed_comparisons':failures,'incomplete':sum(r['state']=='incomplete_results' for r in rows),
            'repeat_warning':bool(suite and baseline and candidate and failures),
            'measurements_independently_verified':False,'promotion_authorized':False,
            'execution_authorized':False,'advisory_only':True}


def main(argv=None):
    import argparse
    import json
    from pathlib import Path
    from .controlled_experiment import MAX_BYTES
    from .conversation_memory import Memory
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--memory-dir',required=True)
    sub=parser.add_subparsers(dest='command',required=True)
    add=sub.add_parser('record')
    for flag in ('protocol','baseline','candidate','protocol-sha256'):
        add.add_argument('--'+flag,required=True)
    show=sub.add_parser('report')
    for flag in ('suite','baseline','candidate'):
        show.add_argument('--'+flag)
    args=parser.parse_args(argv)
    def load(path):
        with open(path,'rb') as handle:
            return handle.read(MAX_BYTES+1)
    try:
        root=Path(args.memory_dir).expanduser()
        if not (root/'conversation_memory.json').is_file():
            raise ValueError('existing_memory_required')
        memory=Memory(root)
        if args.command=='record':
            result=memory.record_experiment(load(args.protocol),load(args.baseline),load(args.candidate),
                                            expected_protocol_sha256=args.protocol_sha256)
        else:
            result=memory.experiment_report(suite=args.suite,baseline=args.baseline,candidate=args.candidate)
    except (OSError,ValueError):
        parser.error('invalid or unavailable comparison history input')
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
