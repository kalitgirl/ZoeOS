"""Owner-only history and point-in-time verified local video retrieval."""
from contextlib import closing
import json
import os
from pathlib import Path
import stat

from .job_journal import _job_path, inspect_job
from .job_progress import _read

MAX_ARTIFACT_BYTES = 2 * 1024**3


def _record(root, job_id):
    folder = _job_path(root, job_id)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Invalid journal directory')
    record = _read(folder / 'record.json')
    if type(record.get('schema_version')) is not int or record['schema_version'] != 1 or record.get('job_id') != job_id:
        raise ValueError('Invalid journal identity')
    return record


def _timestamp(record, key):
    value = record.get(key)
    return value if type(value) is int and 0 < value < 2**63 else None


def _history_item(root, job_id):
    status = 'needs_review'
    completed = None
    try:
        record = _record(root, job_id)
        if record.get('status') in ('started','running','prepared','completed','failed','cancelled','timed_out'):
            status = record['status']
            if status == 'completed':
                completed = _timestamp(record, 'completed_unix_ns')
    except FileNotFoundError:
        if not _job_path(root, job_id).exists() and not _job_path(root, job_id).is_symlink():
            status = 'not_started'
    except (OSError, ValueError, TypeError):
        pass
    return {'job_id':job_id, 'recorded_status':status, 'artifact_candidate':status=='completed',
            'completed_unix_ns':completed}


def _requested_metadata(raw):
    """Only bounded queue-recorded settings; never claim these describe decoded media."""
    if not isinstance(raw, str) or len(raw) > 16384:
        return {}
    try:
        configuration = json.loads(raw)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(configuration, dict):
        return {}
    metadata = {}
    for key in ('adapter', 'model_revision', 'backend', 'precision'):
        value = configuration.get(key)
        if isinstance(value, str) and 0 < len(value) <= 256 and value.isprintable():
            metadata[key] = value
    for key in ('width', 'height', 'frames'):
        value = configuration.get(key)
        if type(value) is int and 0 < value <= 1000000:
            metadata[key] = value
    return metadata


def search_library(queue, *, query='', completed_only=True, before_seq=None, limit=20):
    """Search persisted jobs in bounded blocks; cursor tracks scanned rows, not matches.

    A sparse or empty page may have a continuation. No video is decoded, hashed,
    opened or published here. Status and configuration remain recorded evidence.
    """
    if (not isinstance(query, str) or len(query) > 256 or
            (query and not query.isprintable()) or type(completed_only) is not bool or
            type(limit) is not int or not 1 <= limit <= 50 or
            (before_seq is not None and (type(before_seq) is not int or not 1 <= before_seq < 2**63))):
        raise ValueError('Invalid animation library search')
    needle = query.strip().casefold()
    scan_limit = 200
    with closing(queue._connect()) as db:
        rows = db.execute('SELECT seq,job_id,configuration FROM jobs WHERE (? IS NULL OR seq < ?) ORDER BY seq DESC LIMIT ?',
                          (before_seq,before_seq,scan_limit+1)).fetchall()
    items = []
    scanned = 0
    for row in rows[:scan_limit]:
        scanned += 1
        item = _history_item(queue.root, row['job_id'])
        if completed_only and not item['artifact_candidate']:
            continue
        metadata = _requested_metadata(row['configuration'])
        fields = [item['job_id'], item['recorded_status'].replace('_', ' ')]
        fields.extend(str(value) for value in metadata.values())
        if needle and not any(needle in value.casefold() for value in fields):
            continue
        item['requested_metadata'] = metadata
        items.append(item)
        if len(items) == limit:
            break
    return {'scope':'owned_animation_library', 'items':items, 'scanned_count':scanned,
            'next_before_seq':rows[scanned-1]['seq'] if scanned and scanned < len(rows) else None,
            'content_integrity_verified':False, 'generation_ready':False}


def history(queue, *, before_seq=None, limit=20):
    """Newest queued sequence first. Recorded states are not live or hash-verified."""
    if type(limit) is not int or not 1 <= limit <= 50 or (before_seq is not None and (type(before_seq) is not int or not 1 <= before_seq < 2**63)):
        raise ValueError('Invalid history page')
    with closing(queue._connect()) as db:
        rows = db.execute('SELECT seq,job_id FROM jobs WHERE (? IS NULL OR seq < ?) ORDER BY seq DESC LIMIT ?',
                          (before_seq,before_seq,limit+1)).fetchall()
    items = []
    for row in rows[:limit]:
        job_id = row['job_id']
        items.append(_history_item(queue.root, job_id))
    return {'scope':'owned_generation_history', 'items':items,
            'next_before_seq':rows[limit-1]['seq'] if len(rows)>limit else None,
            'content_integrity_verified':False, 'generation_ready':False}


def retrieve_video(queue, job_id):
    """Only a completed, unreserved, queue-bound local MP4/WebM may be returned."""
    root = queue.root
    _job_path(root, job_id)
    with closing(queue._connect()) as db:
        row = db.execute('SELECT output FROM jobs WHERE job_id=?', (job_id,)).fetchone()
        held = (db.execute('SELECT 1 FROM generation_claim WHERE job_id=?', (job_id,)).fetchone()
                or db.execute('SELECT 1 FROM gpu_batch_reservation WHERE job_id=?', (job_id,)).fetchone())
    if row is None or held:
        raise ValueError('Job missing or reserved')
    output = Path(row['output'])
    if output.parent != root.resolve() or output.suffix.lower() not in ('.mp4','.webm') or output.is_symlink():
        raise ValueError('Output outside private playback scope')
    record = _record(root, job_id)
    artifact = record.get('artifact')
    if (record.get('status') != 'completed' or record.get('output') != str(output)
            or not isinstance(artifact, dict) or type(artifact.get('artifact_bytes')) is not int
            or not 0 < artifact['artifact_bytes'] <= MAX_ARTIFACT_BYTES):
        raise ValueError('No bounded completed artifact')
    checked = inspect_job(root, job_id)
    if (checked['status'] != 'completed' or not checked['output_matches_record'] or checked['staging_present']
            or checked['output_path'] != str(output) or _record(root, job_id) != record):
        raise ValueError('Artifact requires review')
    return {'scope':'verified_local_video', 'job_id':job_id, 'path':str(output),
            'artifact_sha256':artifact['artifact_sha256'], 'artifact_bytes':artifact['artifact_bytes'],
            'completed_unix_ns':_timestamp(record, 'completed_unix_ns'),
            'format':output.suffix.lower()[1:], 'content_integrity_verified':True,
            'continuous_integrity_verified':False, 'generation_ready':False}
