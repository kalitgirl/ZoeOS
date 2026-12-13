"""Durable cooperative playback leases. No automatic expiry or deletion."""
from contextlib import closing
import re
import hashlib
import json
import secrets

from .job_journal import _job_path
from .playback_snapshot import _cache_lock

MAX_LEASES = 32


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS playback_lease (
        lease_id TEXT PRIMARY KEY, artifact_sha256 TEXT NOT NULL,
        format TEXT NOT NULL, job_id TEXT NOT NULL REFERENCES jobs(job_id))''')


def register_locked(queue, digest, fmt, job_id):
    """Called only while the playback cache lock is held."""
    with closing(queue._connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        _schema(db)
        if db.execute('SELECT COUNT(*) FROM playback_lease').fetchone()[0] >= MAX_LEASES:
            raise ValueError('Playback lease capacity reached')
        token = secrets.token_hex(32)
        db.execute('INSERT INTO playback_lease VALUES (?,?,?,?)', (token,digest,fmt,job_id))
    return token


def counts_locked(queue):
    with closing(queue._connect()) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='playback_lease'").fetchone()
        if not exists:
            return {}
        return {(r[0],r[1]):r[2] for r in db.execute('SELECT artifact_sha256,format,COUNT(*) FROM playback_lease GROUP BY artifact_sha256,format')}


def release_playback(queue, lease_id, *, approved=False):
    if approved is not True or not isinstance(lease_id, str) or not re.fullmatch(r'[a-f0-9]{64}', lease_id):
        raise ValueError('Explicit stopped-playback approval required')
    _job_path(queue.root, 'validation')
    with _cache_lock(queue.root), closing(queue._connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        _schema(db)
        removed = db.execute('DELETE FROM playback_lease WHERE lease_id=?', (lease_id,)).rowcount
    return dict(scope='playback_lease_release', released=removed == 1, generation_ready=False)


def inspect_playback_lease(queue, lease_id, job_id, digest, fmt):
    """Reconcile a known lease after a lost response, without releasing anything.

    Absence means no matching token exists at inspection time, not that every
    viewer has stopped. An existing token with mismatched identity is rejected.
    """
    if (not isinstance(lease_id, str) or not re.fullmatch(r'[a-f0-9]{64}', lease_id)
            or not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)
            or fmt not in ('mp4','webm')):
        raise ValueError('Invalid playback lease identity')
    _job_path(queue.root, job_id)
    with _cache_lock(queue.root), closing(queue._connect()) as db, db:
        db.execute('BEGIN')
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='playback_lease'").fetchone()
        row = db.execute('SELECT job_id,artifact_sha256,format FROM playback_lease WHERE lease_id=?', (lease_id,)).fetchone() if exists else None
        if row is not None and tuple(row) != (job_id,digest,fmt):
            raise ValueError('Playback lease identity mismatch')
    return dict(scope='owned_playback_lease_status', job_id=job_id,
                artifact_sha256=digest, format=fmt, active=row is not None,
                viewers_stopped_verified=False, automatic_release=False,
                generation_ready=False)


def _recovery_snapshot(db):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='playback_lease'").fetchone()
    rows = db.execute('SELECT lease_id,artifact_sha256,format,job_id FROM playback_lease ORDER BY lease_id LIMIT ?', (MAX_LEASES+1,)).fetchall() if exists else []
    if len(rows) > MAX_LEASES:
        raise ValueError('Lease inventory exceeds limit')
    values = [dict(row) for row in rows]
    for row in values:
        if (any(not isinstance(row[k], str) or not re.fullmatch(r'[a-f0-9]{64}', row[k]) for k in ('lease_id','artifact_sha256'))
                or row['format'] not in ('mp4','webm') or not isinstance(row['job_id'], str)
                or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', row['job_id'])):
            raise ValueError('Invalid lease inventory')
    digest = hashlib.sha256(json.dumps(values, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return values, digest


def inspect_lease_recovery(queue):
    """Trusted-host review, no lease secrets or claims that a viewer has stopped."""
    _job_path(queue.root, 'validation')
    with _cache_lock(queue.root), closing(queue._connect()) as db:
        rows, digest = _recovery_snapshot(db)
    return dict(scope='playback_lease_recovery_review', snapshot_sha256=digest, count=len(rows),
                leases=[{k:v for k,v in row.items() if k != 'lease_id'} for row in rows],
                viewers_stopped_verified=False, automatic_release=False, generation_ready=False)


def recover_abandoned_leases(queue, expected_sha256, *, approved=False, all_viewers_stopped=False):
    """Release exactly the reviewed inventory only after external stopped-viewer confirmation."""
    if approved is not True or all_viewers_stopped is not True:
        raise ValueError('Explicit recovery and stopped-viewer confirmation required')
    _job_path(queue.root, 'validation')
    with _cache_lock(queue.root), closing(queue._connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        rows, digest = _recovery_snapshot(db)
        if digest != expected_sha256:
            raise ValueError('Lease inventory changed; review again')
        if rows:
            db.execute('DELETE FROM playback_lease')
    return dict(scope='playback_lease_recovery', released_count=len(rows), files_deleted=False,
                viewers_stopped_verified=False, generation_ready=False)
