"""Offline review of supplied source records; no retrieval or fact verification."""
import hashlib
import json
import re
from urllib.parse import urlsplit, urlunsplit

MAX_RECORDS = 64
MAX_INPUT_BYTES = 256000
DAY = 86400
ID = re.compile(r'[a-z][a-z0-9_-]{0,63}')
CHECKS = {
    'current_source_missing': 'Consult a current primary or official source; record its URL and observation date.',
    'older_observations_only': 'Compare the retained observation with a newer primary source.',
    'memory_context_unavailable': 'Ask for the missing discussion or consult available retained dialogue.',
    'no_retained_match': 'Request the original record; absence of a match is not disproof.',
    'owner_reported_objective': 'Check an actual execution receipt or independent test result.',
    'unfinished_prerequisite': 'Verify the unresolved prerequisite before proposing execution.',
}


def recommend_checks(issues):
    return [CHECKS[key] for key in CHECKS if key in issues]


def source_url(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        raise ValueError('invalid_source_url')
    try:
        p = urlsplit(value)
        if p.scheme not in ('https', 'http') or not p.hostname or p.username is not None or p.password is not None:
            raise ValueError('invalid_source_url')
        host = p.hostname.lower()
        port = p.port
        if not re.fullmatch(r'[a-z0-9.-]+', host) or '.' not in host or host.startswith('.') or host.endswith('.'):
            raise ValueError('invalid_source_host')
        netloc = host if port is None or (p.scheme, port) in (('https',443),('http',80)) else f'{host}:{port}'
        return urlunsplit((p.scheme, netloc, p.path or '/', p.query, '')), host
    except (ValueError, UnicodeError):
        raise ValueError('invalid_source_url') from None


def review(records, *, now, max_age_days=30):
    if type(now) not in (int,float) or not 0 <= now <= 253402300799:
        raise ValueError('invalid_review_clock')
    if type(max_age_days) is not int or not 1 <= max_age_days <= 365:
        raise ValueError('invalid_age_policy')
    if not isinstance(records,list) or len(records)>MAX_RECORDS:
        raise ValueError('invalid_record_count')
    grouped = {}
    for row in records:
        if not isinstance(row,dict) or set(row) != {'claim_id','url','observed_at','excerpt','stance'}:
            raise ValueError('invalid_source_record')
        key, at, excerpt, stance = (row[k] for k in ('claim_id','observed_at','excerpt','stance'))
        if (not isinstance(key,str) or not ID.fullmatch(key) or type(at) not in (int,float)
                or not 0 <= at <= now or not isinstance(excerpt,str) or not excerpt.strip()
                or len(excerpt)>2000 or stance not in ('supports','contradicts','unclear')):
            raise ValueError('invalid_source_record')
        url, host = source_url(row['url'])
        digest = hashlib.sha256(excerpt.encode('utf-8')).hexdigest()
        identity = (url,at,digest,stance)
        grouped.setdefault(key,{})[identity] = {'url':url,'host':host,'observed_at':at,
            'excerpt_sha256':digest,'stance':stance,'older_than_policy':now-at>=max_age_days*DAY}
    claims = []
    for key, entries in sorted(grouped.items()):
        sources = [entries[k] for k in sorted(entries)]
        stances = {r['stance'] for r in sources}
        hosts = {r['host'] for r in sources}
        state = ('conflicting_supplied_evidence' if {'supports','contradicts'} <= stances else
                 'older_observations_only' if all(r['older_than_policy'] for r in sources) else
                 'single_host_evidence' if len(hosts)==1 else 'multiple_host_evidence')
        claims.append({'claim_id':key,'state':state,'distinct_hosts':len(hosts),'sources':sources})
    return {'schema_version':1,'as_of':now,'max_age_days':max_age_days,'claims':claims,
            'source_content_retrieved':False,'source_independence_verified':False,
            'factual_accuracy_verified':False,'execution_authorized':False}


def main(argv=None):
    import argparse
    import sys
    import time
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-age-days',type=int,default=30)
    args=parser.parse_args(argv)
    raw=sys.stdin.buffer.read(MAX_INPUT_BYTES+1)
    if len(raw)>MAX_INPUT_BYTES:
        parser.error('input_too_large')
    try:
        def unique(pairs):
            result={}
            for k,v in pairs:
                if k in result:
                    raise ValueError('duplicate_json_key')
                result[k]=v
            return result
        records=json.loads(raw,object_pairs_hook=unique)
        result=review(records,now=time.time(),max_age_days=args.max_age_days)
    except (ValueError,RecursionError,UnicodeError):
        parser.error('invalid_research_records')
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
