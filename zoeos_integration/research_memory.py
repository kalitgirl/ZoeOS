"""Owner-curated, expiring research observations, never verified factual memory."""
import re
from copy import deepcopy
from urllib.parse import urlsplit
from .research_source_review import review, source_url, ID, DAY

TTL = 180 * DAY
MAX_RECORDS = 64
MAX_TIME = 253402300799
HELP = ('Use /memory research add CLAIM_ID UTC_SECONDS supports|contradicts|unclear URL EXCERPT; '
        '/memory research list; /memory research review CLAIM_ID; /memory research show CLAIM_ID; /memory research forget CLAIM_ID CONFIRM.')


def _clock(now):
    if type(now) not in (int,float) or not 0 <= now <= MAX_TIME:
        raise ValueError('invalid_research_clock')


def validate(rows, safe):
    if not isinstance(rows,list) or len(rows)>MAX_RECORDS:
        raise ValueError('invalid_research_memory')
    review(rows,now=MAX_TIME)
    seen = set()
    for row in rows:
        url,_ = source_url(row['url'])
        if (url != row['url'] or urlsplit(url).query or not safe(url) or not safe(row['excerpt'])
                or any(ord(c)<32 for c in row['excerpt'])):
            raise ValueError('invalid_private_research_record')
        key = (row['claim_id'],url,row['observed_at'],row['excerpt'],row['stance'])
        if key in seen:
            raise ValueError('duplicate_research_record')
        seen.add(key)


def active(rows, now, safe):
    _clock(now)
    validate(rows,safe)
    return deepcopy([r for r in rows if now-TTL < r['observed_at'] <= now])


def report(rows, now, safe, claim=None):
    if claim is not None and (not isinstance(claim,str) or not ID.fullmatch(claim)):
        raise ValueError('invalid_claim_id')
    records = [r for r in active(rows,now,safe) if claim is None or r['claim_id']==claim]
    result = review(records,now=now)
    for item in result['claims']:
        latest = {}
        for source in item['sources']:
            url,at = source['url'],source['observed_at']
            latest[url] = max(at,latest.get(url,at))
        for source in item['sources']:
            source['newer_same_url_observation'] = source['observed_at'] < latest[source['url']]
    result['retention_days'] = TTL//DAY
    result['owner_supplied_only'] = True
    return result


def command(rows, argument, now, safe):
    rows = active(rows,now,safe)
    parts = argument.split(maxsplit=1)
    action = parts[0].lower() if parts else 'list'
    arg = parts[1] if len(parts)>1 else ''
    if action == 'add':
        fields = arg.split(maxsplit=4)
        if len(fields)!=5:
            raise ValueError('invalid_research_add')
        claim, stamp, stance, supplied_url, excerpt = fields
        if not re.fullmatch(r'[0-9]{1,12}',stamp) or not ID.fullmatch(claim):
            raise ValueError('invalid_research_add')
        at = int(stamp)
        url,_ = source_url(supplied_url)
        if not now-TTL < at <= now or urlsplit(supplied_url).query or urlsplit(supplied_url).fragment:
            raise ValueError('expired_future_or_private_url')
        row = {'claim_id':claim,'url':url,'observed_at':at,'excerpt':excerpt,'stance':stance}
        validate([row],safe)
        if row not in rows:
            rows.append(row)
        validate(rows,safe)
        return rows, 'Research observation saved as owner-supplied evidence, not a verified fact.'
    if action == 'forget':
        fields = arg.split()
        if len(fields)!=2 or fields[1]!='CONFIRM' or not ID.fullmatch(fields[0]):
            raise ValueError('research_forget_requires_confirmation')
        remaining = [r for r in rows if r['claim_id']!=fields[0]]
        return remaining, 'Matching research observations removed.' if len(remaining)!=len(rows) else 'No matching research observations.'
    if action=='show' and ID.fullmatch(arg):
        matching = sorted((r for r in rows if r['claim_id']==arg),
                          key=lambda r:r['observed_at'],reverse=True)
        lines = ['Owner-supplied excerpts (not independently retrieved or verified):']
        for row in matching[:4]:
            lines.append(f"{row['stance']} | UTC {row['observed_at']} | {row['url'][:500]}\n{row['excerpt'][:1000]}"
                         + (' [display truncated]' if len(row['url'])>500 or len(row['excerpt'])>1000 else ''))
        if len(matching)>4:
            lines.append('Only the four latest observations are displayed.')
        if not matching:
            lines.append('No matching retained research observations.')
        return rows,'\n'.join(lines)
    if (action=='list' and not arg) or (action=='review' and ID.fullmatch(arg)):
        view = report(rows,now,safe,arg if action=='review' else None)
        lines = ['Owner-supplied research observations; no source retrieval or factual verification.']
        for item in view['claims']:
            lines.append(f"{item['claim_id']}: {item['state']} ({len(item['sources'])} observations)")
            if action=='review':
                for source in item['sources'][:12]:
                    suffix = '; newer observation at same URL' if source['newer_same_url_observation'] else ''
                    lines.append(f"{source['stance']} | UTC {source['observed_at']} | {source['url'][:500]} | SHA-256 {source['excerpt_sha256']}{suffix}" + (' [URL display truncated]' if len(source['url'])>500 else ''))
                if len(item['sources'])>12:
                    lines.append('Only twelve provenance records displayed; use the local research report for the full set.')
        if not view['claims']:
            lines.append('No matching retained research observations.')
        return rows,'\n'.join(lines)
    raise ValueError('invalid_research_command')
