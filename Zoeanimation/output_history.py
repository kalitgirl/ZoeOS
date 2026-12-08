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
        status = 'needs_review'
        try:
            record = _record(queue.root, job_id)
            if record.get('status') in ('started','running','prepared','completed','failed','cancelled','timed_out'):
                status = record['status']
        except FileNotFoundError:
            if not _job_path(queue.root, job_id).exists() and not _job_path(queue.root, job_id).is_symlink():
                status = 'not_started'
        except (OSError, ValueError, TypeError):
            pass
        items.append({'job_id':job_id, 'recorded_status':status, 'artifact_candidate':status=='completed'})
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
            'format':output.suffix.lower()[1:], 'content_integrity_verified':True,
            'continuous_integrity_verified':False, 'generation_ready':False}
