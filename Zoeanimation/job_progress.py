"""Bounded stage snapshots; no estimated percentage, ETA or readiness claim."""
import json
import os
from pathlib import Path
import stat
from time import monotonic_ns
from .progress_resources import validated_sample

STAGES = ('worker_setup', 'model_loading', 'input_preparation', 'inference',
          'video_encoding', 'video_validation', 'finalising')


def _read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('Expected regular snapshot')
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError('Snapshot too large')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('Invalid snapshot')
    return value


class ProgressWriter:
    def __init__(self, work: Path):
        self.work = work
        self.started = monotonic_ns()
        self.index = -1
        self.resource_sampler = None

    def mark(self, stage):
        index = STAGES.index(stage)
        if index <= self.index:
            raise ValueError('Progress stage must advance')
        snapshot = {'schema_version': 1, 'stage': stage, 'sequence': index,
                    'elapsed_ns': monotonic_ns() - self.started}
        if self.resource_sampler is not None:
            try:
                sample = validated_sample(self.resource_sampler())
                if sample is not None:
                    snapshot['resources'] = sample
            except Exception:
                pass  # Optional telemetry cannot abort generation.
        temporary = self.work / 'progress.tmp'
        temporary.write_text(json.dumps(snapshot))
        os.replace(temporary, self.work / 'progress.json')
        self.index = index


def read_stage(work):
    try:
        value = _read(work / 'progress.json')
        index = value.get('sequence')
        elapsed = value.get('elapsed_ns')
        if (type(value.get('schema_version')) is not int or value['schema_version'] != 1
                or type(index) is not int or not 0 <= index < len(STAGES)
                or value.get('stage') != STAGES[index]
                or type(elapsed) is not int or elapsed < 0):
            return None
        result = {'stage': STAGES[index], 'sequence': index, 'elapsed_seconds_at_stage': elapsed / 1e9}
        sample = validated_sample(value.get('resources'))
        if sample is not None:
            result['resources'] = sample
        return result
    except (OSError, ValueError, TypeError):
        return None


def inspect_progress(root, job_id):
    """Read only; a last observed stage is not proof the worker is still running."""
    from .job_journal import _job_path, inspect_job
    job = _job_path(root, job_id)
    result = {'job_id': job_id, 'status': 'not_started', 'stage': None,
              'elapsed_seconds_at_stage': None, 'total_elapsed_seconds': None,
              'percent': None, 'eta_seconds': None, 'generation_ready': False}
    try:
        status = inspect_job(root, job_id)
        result['status'] = status['status']
        record = _read(job / 'record.json')
        if record.get('job_id') != job_id or record.get('schema_version') != 1:
            return result
        elapsed = record.get('elapsed_ns')
        if type(elapsed) is int and elapsed >= 0:
            result['total_elapsed_seconds'] = elapsed / 1e9
        if result['status'] != 'active' or not record.get('staging'):
            return result
        output, staging = Path(record['output']), Path(record['staging'])
        if (not output.is_absolute() or not staging.is_absolute() or staging.parent != output.parent
                or not staging.name.startswith('.zoe-animation-') or staging.is_symlink()):
            return result
        info = staging.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            return result
        stage = read_stage(staging)
        if stage is not None:
            result.update(stage)
        return result
    except (OSError, ValueError, TypeError, KeyError):
        return result


def inspect_queue_progress(queue, *, limit=100):
    """Bounded snapshot of queued, single-worker and batch jobs, no tokens or prompts."""
    from contextlib import closing
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('Invalid monitor limit')
    with closing(queue._connect()) as db:
        rows = db.execute('''SELECT j.job_id, c.state AS claim_state,
            CASE WHEN r.job_id IS NULL THEN NULL ELSE COALESCE(e.state,'reserved') END AS batch_state,
            e.outcome FROM jobs j LEFT JOIN generation_claim c ON c.job_id=j.job_id
            LEFT JOIN gpu_batch_reservation r ON r.job_id=j.job_id
            LEFT JOIN gpu_batch_execution e ON e.job_id=j.job_id
            ORDER BY j.priority DESC,j.seq ASC LIMIT ?''', (limit+1,)).fetchall()
    jobs = [dict(inspect_progress(queue.root, r['job_id']), claim_state=r['claim_state'],
                 batch_state=r['batch_state'], batch_outcome=r['outcome']) for r in rows[:limit]]
    return {'scope': 'read_only_queue_progress', 'jobs': jobs, 'truncated': len(rows)>limit,
            'generation_ready': False}
