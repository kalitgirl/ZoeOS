"""Owner-scoped, bounded derived previews. No source video is mutated."""
from contextlib import closing
import base64
import binascii
import hashlib
import json
import math
import re

from .output_history import retrieve_video
from .job_journal import _job_path
from .playback_snapshot import _cache_lock, _private_folder
from .worker_publication import verify_staged_artifact

MAX_ENTRIES = 32
MAX_THUMBNAIL_BYTES = 16000
MAX_PAYLOAD_BYTES = 24576


def _identity(queue, db, lease_id):
    if not isinstance(lease_id, str) or not re.fullmatch(r'[a-f0-9]{64}', lease_id):
        raise ValueError('Invalid lease')
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='playback_lease'").fetchone()
    lease = db.execute('SELECT * FROM playback_lease WHERE lease_id=?', (lease_id,)).fetchone() if exists else None
    if lease is None:
        raise ValueError('Active playback lease required')
    receipt = retrieve_video(queue, lease['job_id'])
    digest, fmt, size = receipt['artifact_sha256'], receipt['format'], receipt['artifact_bytes']
    if digest != lease['artifact_sha256'] or fmt != lease['format'] or fmt != 'mp4':
        raise ValueError('Preview identity changed or unsupported format')
    target = queue.root / ('.playback-'+digest+'-'+fmt) / ('video.'+fmt)
    _private_folder(target.parent)
    verify_staged_artifact(target, dict(scope='executor_wall_time_and_artifact', generation_ready=False,
                                        artifact_sha256=digest, artifact_bytes=size))
    return digest, fmt, size


def _validate(payload):
    if not isinstance(payload, dict) or set(payload) != {'duration','width','height','nominal_fps','embedded_creation_seconds','jpeg','thumbnail_sha256'}:
        raise ValueError('Invalid preview fields')
    for key, upper in (('duration', 1e9), ('nominal_fps', 10000), ('embedded_creation_seconds', 253402300799)):
        value = payload[key]
        if value is not None and (type(value) not in (int,float) or not 0 < value <= upper or not math.isfinite(value)):
            raise ValueError('Invalid preview measurement')
    for key in ('width','height'):
        value = payload[key]
        if value is not None and (type(value) is not int or not 1 <= value <= 1000000):
            raise ValueError('Invalid preview dimension')
    if (payload['width'] is None) != (payload['height'] is None):
        raise ValueError('Incomplete dimensions')
    encoded = payload['jpeg']
    if not isinstance(encoded, str) or len(encoded) > 4*((MAX_THUMBNAIL_BYTES+2)//3):
        raise ValueError('Thumbnail too large')
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('Invalid thumbnail encoding') from None
    if (not 4 <= len(data) <= MAX_THUMBNAIL_BYTES or not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9')
            or hashlib.sha256(data).hexdigest() != payload['thumbnail_sha256']):
        raise ValueError('Thumbnail integrity mismatch')
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False)
    if len(raw.encode()) > MAX_PAYLOAD_BYTES:
        raise ValueError('Preview payload too large')
    return raw


def preview_catalogue(queue, lease_id, *, payload=None):
    """Read or save a native-supplied derivative under a currently verified lease.

    JPEG hash verifies stored bytes, not that the thumbnail depicts the source.
    Native ImageIO independently validates dimensions before decoding.
    At capacity no entry is automatically deleted; existing identities may be refreshed.
    """
    _job_path(queue.root, 'validation')
    with _cache_lock(queue.root), closing(queue._connect()) as db, db:
        digest, fmt, size = _identity(queue, db, lease_id)
        key = (digest, fmt, size)
        result = dict(scope='owned_preview_catalogue', artifact_sha256=digest, format=fmt,
                      artifact_bytes=size, preview=None, stored=False, generation_ready=False)
        db.execute('BEGIN IMMEDIATE')
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='animation_preview_catalogue'").fetchone()
        if payload is None:
            if not exists:
                return result
            row = db.execute('SELECT length(payload),payload_sha256 FROM animation_preview_catalogue WHERE digest=? AND format=? AND size=?', key).fetchone()
            if row is None or not 0 < row[0] <= MAX_PAYLOAD_BYTES:
                return result
            raw = db.execute('SELECT payload FROM animation_preview_catalogue WHERE digest=? AND format=? AND size=?', key).fetchone()[0]
            if not isinstance(raw, str) or hashlib.sha256(raw.encode()).hexdigest() != row[1]:
                return result
            try:
                value = json.loads(raw)
                _validate(value)
            except (ValueError, TypeError, RecursionError):
                return result
            result['preview'] = value
            return result
        raw = _validate(payload)
        db.execute('''CREATE TABLE IF NOT EXISTS animation_preview_catalogue (
            digest TEXT NOT NULL, format TEXT NOT NULL, size INTEGER NOT NULL,
            payload TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
            PRIMARY KEY(digest, format, size))''')
        current = db.execute('SELECT 1 FROM animation_preview_catalogue WHERE digest=? AND format=? AND size=?', key).fetchone()
        if current is None and db.execute('SELECT COUNT(*) FROM animation_preview_catalogue').fetchone()[0] >= MAX_ENTRIES:
            return result
        db.execute('''INSERT INTO animation_preview_catalogue VALUES (?,?,?,?,?)
                      ON CONFLICT(digest, format, size) DO UPDATE SET payload=excluded.payload,
                      payload_sha256=excluded.payload_sha256''', (*key, raw, hashlib.sha256(raw.encode()).hexdigest()))
        result['stored'] = True
        return result
