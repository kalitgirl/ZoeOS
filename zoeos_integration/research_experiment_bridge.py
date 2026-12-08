"""Read-only proposals from retained observations and a supplied benchmark snapshot."""
import hashlib
import json
import re
from dataclasses import asdict
from .evolution_research import Finding, Gap, plan_experiments
from .research_source_review import ID, DAY

MAX_BYTES = 16384
MAX_AGE = 30 * DAY
FIELDS = {'schema_version','capability','suite_id','revision','observed_at','passed','total','target','importance'}


def _unique(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate_benchmark_key')
        result[key] = value
    return result


def benchmark(raw, now):
    if type(now) not in (int,float) or not 0 <= now <= 253402300799:
        raise ValueError('invalid_clock')
    if not isinstance(raw,bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('invalid_benchmark_size')
    try:
        row = json.loads(raw,object_pairs_hook=_unique)
    except (ValueError,RecursionError) as exc:
        raise ValueError('invalid_benchmark_json') from exc
    if (not isinstance(row,dict) or set(row)!=FIELDS or type(row['schema_version']) is not int or row['schema_version']!=1
            or any(not isinstance(row[k],str) or not ID.fullmatch(row[k]) for k in ('capability','suite_id'))
            or not isinstance(row['revision'],str) or not re.fullmatch(r'[0-9a-f]{40}',row['revision'])
            or type(row['observed_at']) not in (int,float) or not 0<=row['observed_at']<=now
            or now-row['observed_at']>=MAX_AGE
            or type(row['passed']) is not int or type(row['total']) is not int
            or not 10<=row['total']<=1000000 or not 0<=row['passed']<=row['total']
            or type(row['target']) not in (int,float) or not 0<=row['target']<=1
            or type(row['importance']) not in (int,float) or not 0<row['importance']<=5):
        raise ValueError('invalid_or_stale_benchmark')
    return {**row,'baseline_score':row['passed']/row['total'],'snapshot_sha256':hashlib.sha256(raw).hexdigest()}


def propose(memory, claim_id, raw, *, now=None):
    """Explicit local operator mapping from one claim to one capability; no execution."""
    if not isinstance(claim_id,str) or not ID.fullmatch(claim_id):
        raise ValueError('invalid_claim_id')
    now = memory.clock() if now is None else now
    measured = benchmark(raw,now)
    report = memory.research_report(claim_id)
    result = {'schema_version':1,'claim_id':claim_id,'benchmark':measured,'experiments':[],
              'sources':[],'benchmark_independently_verified':False,'source_claim_verified':False,
              'approval_required':True,'execution_authorized':False,'promotion_authorized':False}
    claims = report['claims']
    if not claims:
        result['state']='no_retained_evidence'
        return result
    sources = claims[0]['sources']
    result['sources'] = sources
    if any(s['stance']=='contradicts' for s in sources):
        result['state']='conflicting_or_contradicting_evidence'
        return result
    supporting = [s for s in sources if s['stance']=='supports' and 0<=now-s['observed_at']<MAX_AGE]
    if not supporting:
        result['state']='no_recent_supporting_observation'
        return result
    source = max(supporting,key=lambda s:(s['observed_at'],s['url'],s['excerpt_sha256']))
    gap = Gap(measured['capability'],measured['baseline_score'],measured['target'],measured['importance'])
    finding = Finding(claim_id,'Investigate retained claim '+claim_id,source['url'],str(source['observed_at']),
                      measured['capability'],'Owner-supplied hypothesis; verify independently.')
    result['experiments'] = [asdict(e) for e in plan_experiments([finding],[gap])]
    result['state'] = 'proposed_for_review' if result['experiments'] else 'no_positive_gap'
    if result['experiments']:
        result['validation_required'] = ['Verify original source and benchmark artefact independently.',
            'Pre-register the change and acceptance threshold; use identical suite and cases for baseline and candidate.',
            'Run regression checks and independently review results before any promotion.']
    return result


def main(argv=None):
    import argparse
    from pathlib import Path
    from .conversation_memory import Memory
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--memory-dir',required=True)
    parser.add_argument('--claim',required=True)
    parser.add_argument('--benchmark',required=True)
    args = parser.parse_args(argv)
    try:
        root=Path(args.memory_dir).expanduser()
        if not (root/'conversation_memory.json').is_file():
            raise ValueError('existing_memory_required')
        with open(args.benchmark,'rb') as handle:
            raw=handle.read(MAX_BYTES+1)
        result=propose(Memory(root),args.claim,raw)
    except (OSError,ValueError) as exc:
        parser.error('invalid or unavailable research or benchmark input')
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
