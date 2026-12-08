"""Durable cooperative playback leases. No automatic expiry or deletion."""
from contextlib import closing
import re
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
