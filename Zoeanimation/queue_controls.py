"""Explicit host-side priority changes; never controls an active process."""
from contextlib import closing
from pathlib import Path

from .job_journal import _job_path


def reprioritise(queue, job_id, *, expected_priority, new_priority, approved=False):
    if approved is not True:
        raise ValueError('Explicit priority approval required')
    if any(type(p) is not int or not -100 <= p <= 100 for p in (expected_priority, new_priority)):
        raise ValueError('Invalid priority')
    _job_path(queue.root, job_id)
    with closing(queue._connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM jobs WHERE job_id=?', (job_id,)).fetchone()
        if row is None or row['priority'] != expected_priority:
            raise ValueError('Unknown job or priority changed')
        if (db.execute('SELECT 1 FROM generation_claim WHERE job_id=?', (job_id,)).fetchone()
                or db.execute('SELECT 1 FROM gpu_batch_reservation WHERE job_id=?', (job_id,)).fetchone()
                or db.execute('SELECT 1 FROM jobs WHERE retry_of=?', (job_id,)).fetchone()):
            raise ValueError('Reserved or superseded job')
        queue._new_id(job_id)
        output = Path(row['output'])
        if output.exists() or output.is_symlink() or (row['retry_of'] is not None and not queue._retry_still_allowed(row)):
            raise ValueError('Output or retry requires review')
        db.execute('UPDATE jobs SET priority=? WHERE job_id=?', (new_priority, job_id))
        return {'job_id': job_id, 'previous_priority': expected_priority, 'priority': new_priority,
                'state_modified': expected_priority != new_priority, 'generation_ready': False}
