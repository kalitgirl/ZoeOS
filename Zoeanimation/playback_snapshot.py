"""Bounded private playback copies, independent of original output edits."""
from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat

from .job_journal import _sync_dir
from .output_history import retrieve_video, MAX_ARTIFACT_BYTES
from .worker_publication import verify_staged_artifact

PREFIX = '.playback-'
MAX_COPIES = 8
MAX_TOTAL_BYTES = 2 * 1024**3


@contextmanager
def _cache_lock(root):
    fd = os.open(root / '.playback.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, 'rb+') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('Invalid playback lock')
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def _private_folder(folder):
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Invalid playback directory')


def _cache_entries(root):
    count = total = 0
    for folder in root.iterdir():
        if not folder.name.startswith(PREFIX):
            continue
        count += 1
        if count > MAX_COPIES or not re.fullmatch(r'\.playback-[a-f0-9]{64}-(mp4|webm)', folder.name):
            raise ValueError('Playback cache requires review')
        _private_folder(folder)
        files = list(folder.iterdir())
        if len(files) != 1 or files[0].name != 'video.'+folder.name.rsplit('-', 1)[1]:
            raise ValueError('Playback cache requires review')
        info = files[0].lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o277 or not 0 < info.st_size <= MAX_ARTIFACT_BYTES:
            raise ValueError('Invalid playback cache file')
        total += info.st_size
    return count, total


def prepare_playback(queue, job_id, *, lease=False, include_preview=False):
    """Reverify original, then copy verified bytes. Never delete a prior copy."""
    if type(lease) is not bool or type(include_preview) is not bool or (include_preview and not lease):
        raise ValueError("Invalid playback lease or preview option")
    root = queue.root
    from .job_journal import _job_path
    _job_path(root, job_id)
    with _cache_lock(root):
        receipt = retrieve_video(queue, job_id)
        digest, size, fmt = receipt['artifact_sha256'], receipt['artifact_bytes'], receipt['format']
        folder = root / (PREFIX+digest+'-'+fmt)
        target = folder / ('video.'+fmt)
        telemetry = dict(scope='executor_wall_time_and_artifact', generation_ready=False,
                         artifact_sha256=digest, artifact_bytes=size)
        count, total = _cache_entries(root)
        if folder.exists():
            verify_staged_artifact(target, telemetry)
        else:
            if count >= MAX_COPIES or total + size > MAX_TOTAL_BYTES or shutil.disk_usage(root).free < size:
                raise ValueError('Playback cache capacity unavailable')
            folder.mkdir(mode=0o700)
            try:
                fd = os.open(Path(receipt['path']), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, 'rb') as source:
                    before = os.fstat(source.fileno())
                    if not stat.S_ISREG(before.st_mode) or before.st_size != size:
                        raise ValueError('Original video changed')
                    out = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                    with os.fdopen(out, 'wb') as dest:
                        written = 0
                        h = hashlib.sha256()
                        for block in iter(lambda: source.read(1024**2), b''):
                            written += len(block)
                            if written > size:
                                raise ValueError('Original video changed')
                            dest.write(block)
                            h.update(block)
                        if written != size or h.hexdigest() != digest:
                            raise ValueError('Original video changed')
                        dest.flush()
                        os.fchmod(dest.fileno(), 0o400)
                        os.fsync(dest.fileno())
                verify_staged_artifact(target, telemetry)
                _sync_dir(folder)
                _sync_dir(root)
            except BaseException:
                shutil.rmtree(folder)
                raise
        result = dict(receipt, scope='verified_playback_snapshot', path=str(target), continuous_integrity_verified=False)
        if lease:
            from .playback_leases import register_locked
            result['lease_id'] = register_locked(queue, digest, fmt, job_id)
        if include_preview:
            from .preview_catalogue import read_after_verified_acquisition
            try:
                result['saved_preview'] = read_after_verified_acquisition(queue, digest, fmt, size)
            except (OSError, ValueError, TypeError, sqlite3.Error, RecursionError):
                # Derivatives are optional; do not strand a successfully registered lease.
                result['saved_preview'] = None
    return result
