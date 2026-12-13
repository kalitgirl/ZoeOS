"""Trusted-host video export and explicit, conservative playback cache management."""
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile

from .job_journal import _job_path, _sync_dir
from .output_history import retrieve_video
from .playback_snapshot import PREFIX, MAX_COPIES, MAX_TOTAL_BYTES, _cache_lock, _cache_entries
from .worker_publication import verify_staged_artifact


def _telemetry(digest, size):
    return dict(scope='executor_wall_time_and_artifact', generation_ready=False,
                artifact_sha256=digest, artifact_bytes=size)


def export_video(queue, job_id, destination, *, approved=False, expected_sha256=None):
    """Export exact recorded bytes to a new host-selected path, never overwrite."""
    if approved is not True or not isinstance(destination, Path) or not destination.is_absolute():
        raise ValueError('Explicit absolute export destination required')
    receipt = retrieve_video(queue, job_id)
    if expected_sha256 is not None and expected_sha256 != receipt['artifact_sha256']:
        raise ValueError('Approved export digest changed')
    parent = destination.parent.resolve(strict=True)
    root = queue.root.resolve()
    destination = parent / destination.name
    if (not parent.is_dir() or parent == root or root in parent.parents
            or destination.suffix.lower() != '.' + receipt['format']
            or destination.exists() or destination.is_symlink()):
        raise ValueError('Export destination must be unused and outside the private queue')
    digest, size = receipt['artifact_sha256'], receipt['artifact_bytes']
    with tempfile.TemporaryDirectory(prefix='.zoe-export-', dir=parent) as work:
        staged = Path(work) / 'video'
        fd = os.open(receipt['path'], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source, staged.open('xb') as target:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != size:
                raise ValueError('Source changed')
            h = hashlib.sha256()
            total = 0
            for chunk in iter(lambda: source.read(1024**2), b''):
                total += len(chunk)
                if total > size:
                    raise ValueError('Source changed')
                target.write(chunk)
                h.update(chunk)
            if total != size or h.hexdigest() != digest:
                raise ValueError('Source changed')
            target.flush()
            os.fchmod(target.fileno(), 0o600)
            os.fsync(target.fileno())
        verify_staged_artifact(staged, _telemetry(digest, size))
        os.link(staged, destination, follow_symlinks=False)
        _sync_dir(parent)
    return dict(scope='verified_video_export', job_id=job_id, path=str(destination),
                artifact_sha256=digest, artifact_bytes=size, original_modified=False,
                generation_ready=False)


def inspect_cache(queue):
    root = queue.root
    _job_path(root, 'validation')
    with _cache_lock(root):
        count, total = _cache_entries(root)
        from .playback_leases import counts_locked
        leases = counts_locked(queue)
        entries = []
        for folder in sorted(root.iterdir()):
            if not folder.name.startswith(PREFIX):
                continue
            digest, fmt = folder.name[len(PREFIX):].rsplit('-', 1)
            size = (folder / ('video.'+fmt)).lstat().st_size
            entries.append(dict(artifact_sha256=digest, format=fmt, artifact_bytes=size,
                                safe_to_delete=False, lease_count=leases.get((digest,fmt), 0)))
    return dict(scope='playback_cache_inventory', entries=entries, count=count, total_bytes=total,
                max_copies=MAX_COPIES, max_total_bytes=MAX_TOTAL_BYTES, active_leases=sum(leases.values()),
                content_integrity_verified=False, automatic_cleanup=False, generation_ready=False)


def remove_cache_copy(queue, digest, fmt, *, approved=False, playback_stopped=False):
    """Trusted host must establish that all viewers have stopped; no HTTP deletion."""
    if (approved is not True or playback_stopped is not True or not isinstance(digest, str)
            or not re.fullmatch(r'[a-f0-9]{64}', digest) or fmt not in ('mp4','webm')):
        raise ValueError('Explicit cleanup and stopped-playback confirmation required')
    root = queue.root
    _job_path(root, 'validation')
    with _cache_lock(root):
        _cache_entries(root)
        from .playback_leases import counts_locked
        if counts_locked(queue).get((digest,fmt), 0):
            raise ValueError("Playback copy has active leases")
        folder = root / (PREFIX+digest+'-'+fmt)
        target = folder / ('video.'+fmt)
        size = target.lstat().st_size
        verify_staged_artifact(target, _telemetry(digest, size))
        target.unlink()
        folder.rmdir()
        _sync_dir(root)
    return dict(scope='playback_cache_removal', artifact_sha256=digest, format=fmt,
                removed_bytes=size, original_modified=False, generation_ready=False)
