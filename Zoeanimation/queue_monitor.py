"""Bounded read-only queue projection for the native monitor; never creates a database."""
from contextlib import closing
import json
import sqlite3
from pathlib import Path

from .job_journal import _job_path
from .job_progress import inspect_progress


def snapshot_queue(root: Path, *, limit=100):
    _job_path(root, 'validation')
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Invalid queue monitor limit')
    database = root / 'generation_queue.sqlite3'
    result = {'schema_version': 1, 'scope': 'read_only_queue_monitor',
              'jobs': [], 'truncated': False, 'generation_ready': False}
    if database.is_symlink():
        raise ValueError('Linked queue database')
    if not database.exists():
        return result
    if not database.is_file():
        raise ValueError('Expected regular queue database')
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        rows = db.execute('''SELECT j.job_id,j.configuration,j.priority,c.state AS claim_state,
            CASE WHEN r.job_id IS NULL THEN NULL ELSE COALESCE(e.state,'reserved') END AS batch_state,
            COALESCE(r.identity_json,g.identity_json) AS identity_json
            FROM jobs j LEFT JOIN generation_claim c ON c.job_id=j.job_id
            LEFT JOIN generation_gpu_binding g ON g.slot=c.slot
            LEFT JOIN gpu_batch_reservation r ON r.job_id=j.job_id
            LEFT JOIN gpu_batch_execution e ON e.job_id=j.job_id
            ORDER BY j.priority DESC,j.seq ASC LIMIT ?''', (limit+1,)).fetchall()
    for row in rows[:limit]:
        config = json.loads(row['configuration'])
        backend, precision = config['backend'], config['precision']
        if backend not in ('cpu','cuda','rocm','mps') or precision not in ('fp32','fp16','bf16'):
            raise ValueError('Invalid queued runtime')
        index = None
        if row['identity_json'] is not None:
            identity = json.loads(row['identity_json'])
            index = identity['device_index']
            if identity['backend'] != backend or type(index) is not int or not 0 <= index <= 65535:
                raise ValueError('Invalid GPU assignment')
        progress = inspect_progress(root, row['job_id'])
        result['jobs'].append(dict(progress, backend=backend, precision=precision,
                                   gpu_index=index, priority=row['priority'], claim_state=row['claim_state'], batch_state=row['batch_state']))
    result['truncated'] = len(rows) > limit
    return result
