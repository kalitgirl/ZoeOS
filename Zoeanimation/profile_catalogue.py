"""Bounded, metadata-only projection of explicitly approved generation profiles."""
from contextlib import closing
import json
import re


def store_summary(db, profile, digest):
    """Called only inside the same trusted transaction as profile approval."""
    c = profile.budget.configuration
    summary = {'profile_id': profile.profile_id, 'approval_sha256': digest,
               'preset': profile.preset, 'width': c.width, 'height': c.height,
               'frames': c.frames, 'fps': profile.fps, 'steps': profile.steps,
               'backend': c.backend, 'precision': c.precision,
               'device_index': profile.runtime.device_index}
    encoded = json.dumps(summary, sort_keys=True, separators=(',', ':'))
    db.execute('''CREATE TABLE IF NOT EXISTS approved_profile_summary (
        profile_id TEXT PRIMARY KEY REFERENCES approved_generation_profile(profile_id),
        digest TEXT NOT NULL, summary TEXT NOT NULL)''')
    row = db.execute('SELECT digest,summary FROM approved_profile_summary WHERE profile_id=?', (profile.profile_id,)).fetchone()
    if row is not None:
        if row['digest'] != digest or row['summary'] != encoded:
            raise ValueError('Existing profile summary changed')
    else:
        db.execute('INSERT INTO approved_profile_summary VALUES (?,?,?)', (profile.profile_id, digest, encoded))


def _valid_summary(value, profile_id, digest):
    fields = {'profile_id', 'approval_sha256', 'preset', 'width', 'height', 'frames', 'fps', 'steps', 'backend', 'precision', 'device_index'}
    if (not isinstance(value, dict) or set(value) != fields or value['profile_id'] != profile_id
            or value['approval_sha256'] != digest or not isinstance(profile_id, str)
            or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', profile_id) or not isinstance(digest, str)
            or not re.fullmatch(r'[a-f0-9]{64}', digest) or value['preset'] not in ('base', 'distilled')):
        return False
    for key, low, high in (('width', 1, 2048), ('height', 1, 2048), ('frames', 5, 241), ('fps', 1, 60), ('steps', 1, 100)):
        if type(value[key]) is not int or not low <= value[key] <= high:
            return False
    if (value['frames']-1) % 4:
        return False
    backend, precision, index = value['backend'], value['precision'], value['device_index']
    if backend == 'cpu':
        return precision == 'fp32' and index is None
    if backend == 'mps':
        return precision in ('fp32', 'fp16') and index is None
    return (backend in ('cuda', 'rocm') and precision in ('fp32', 'fp16', 'bf16')
            and type(index) is int and 0 <= index <= 65535)


def inspect_catalogue(queue, *, limit=100):
    """Approval summaries only: not a new checkpoint, licence or capacity check."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Invalid catalogue limit')
    result = {'schema_version': 1, 'scope': 'approved_profile_catalogue', 'profiles': [],
              'truncated': False, 'legacy_profiles_present': False, 'generation_ready': False}
    with closing(queue._connect()) as db:
        db.execute('BEGIN')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('approved_generation_profile','approved_profile_summary')")}
        if 'approved_generation_profile' not in tables:
            return result
        if 'approved_profile_summary' not in tables:
            result['legacy_profiles_present'] = db.execute('SELECT 1 FROM approved_generation_profile LIMIT 1').fetchone() is not None
            return result
        result['legacy_profiles_present'] = db.execute('''SELECT 1 FROM approved_generation_profile p
            LEFT JOIN approved_profile_summary s ON s.profile_id=p.profile_id AND s.digest=p.digest
            WHERE s.profile_id IS NULL LIMIT 1''').fetchone() is not None
        rows = db.execute('''SELECT p.profile_id,p.digest,s.summary FROM approved_generation_profile p
            JOIN approved_profile_summary s ON s.profile_id=p.profile_id AND s.digest=p.digest
            ORDER BY p.profile_id LIMIT ?''', (limit+1,)).fetchall()
    for row in rows[:limit]:
        if not isinstance(row['summary'], str) or len(row['summary']) > 4096:
            raise ValueError('Invalid profile summary')
        summary = json.loads(row['summary'])
        if not _valid_summary(summary, row['profile_id'], row['digest']):
            raise ValueError('Invalid profile summary')
        result['profiles'].append(summary)
    result['truncated'] = len(rows) > limit
    return result
