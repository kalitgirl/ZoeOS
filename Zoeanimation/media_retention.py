"""Durable staged-media ownership records; never deletes or resumes a job."""
from contextlib import closing
from itertools import islice
import re


PREFIX = '.reviewed-media-'


def validate_binding(binding):
    fields = {'folder_id', 'reference_name', 'reference_sha256', 'reference_bytes',
              'driving_name', 'driving_sha256', 'driving_bytes'}
    if not isinstance(binding, dict) or set(binding) != fields:
        raise ValueError('Invalid media binding')
    for key in ('folder_id', 'reference_sha256', 'driving_sha256'):
        if not isinstance(binding[key], str) or not re.fullmatch(r'[a-f0-9]{64}', binding[key]):
            raise ValueError('Invalid media digest')
    for role, suffixes, limit in (('reference', 'png|jpg|jpeg|webp', 64*1024**2),
                                   ('driving', 'mp4|mov|mkv|webm', 512*1024**2)):
        name, size = binding[role+'_name'], binding[role+'_bytes']
        if not isinstance(name, str) or not re.fullmatch(role+r'\.('+suffixes+r')', name) or type(size) is not int or not 0 < size <= limit:
            raise ValueError('Invalid retained media')


def store_binding(db, job_id, binding):
    validate_binding(binding)
    db.execute('''CREATE TABLE IF NOT EXISTS reviewed_media_binding (
        job_id TEXT PRIMARY KEY REFERENCES reviewed_submission(job_id),
        folder_id TEXT UNIQUE NOT NULL, reference_name TEXT NOT NULL,
        reference_sha256 TEXT NOT NULL, reference_bytes INTEGER NOT NULL,
        driving_name TEXT NOT NULL, driving_sha256 TEXT NOT NULL, driving_bytes INTEGER NOT NULL)''')
    db.execute('INSERT INTO reviewed_media_binding VALUES (?,?,?,?,?,?,?,?)',
               (job_id, *(binding[k] for k in ('folder_id','reference_name','reference_sha256','reference_bytes',
                                                'driving_name','driving_sha256','driving_bytes'))))


def inspect_retention(owner, *, limit=100):
    """Bounded conservative inventory; absence of a binding is not permission to delete."""
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('Invalid retention limit')
    root = owner.queue.root
    with owner.media._lock, closing(owner.queue._connect()) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reviewed_media_binding'").fetchone()
        rows = db.execute('SELECT * FROM reviewed_media_binding ORDER BY job_id LIMIT ?', (limit+1,)).fetchall() if exists else []
        bindings = {}
        for row in rows[:limit]:
            validate_binding({k: row[k] for k in row.keys() if k != 'job_id'})
            bindings[row['folder_id']] = row
        pending = set(owner.media._pending)
        folders = list(islice(root.iterdir(), limit+1))
        truncated = len(rows)>limit or len(folders)>limit
        found = set()
        items = []
        for folder in folders[:limit]:
            if not re.fullmatch(re.escape(PREFIX)+r'[a-f0-9]{64}', folder.name):
                continue
            identifier = folder.name[len(PREFIX):]
            found.add(identifier)
            row = bindings.get(identifier)
            status = 'unbound_requires_review'
            if folder.is_symlink() or not folder.is_dir():
                status = 'invalid_folder'
            elif row is not None:
                status = 'bound_media_present' if all((folder / row[k]).is_file() and not (folder / row[k]).is_symlink() for k in ('reference_name','driving_name')) else 'bound_media_missing'
            elif identifier in pending:
                status = 'pending_review'
            items.append({'job_id': row['job_id'] if row else None, 'status': status, 'safe_to_delete': False})
        if not truncated:
            items.extend({'job_id': row['job_id'], 'status': 'bound_folder_missing', 'safe_to_delete': False}
                         for identifier,row in bindings.items() if identifier not in found)
    return {'scope': 'retained_media_inventory', 'items': items, 'truncated': truncated,
            'content_integrity_verified': False, 'automatic_cleanup': False, 'generation_ready': False}
