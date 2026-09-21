"""Bounded local JSON reads and serialized atomic runtime-state writes."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import stat
import tempfile


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("nonfinite_json_value")


def decode(raw):
    return json.loads(raw, object_pairs_hook=_object, parse_constant=_constant)


def check_path(path):
    path = Path(path).absolute()
    for part in (path, *path.parents):
        if part.is_symlink():
            raise ValueError("runtime_path_symlink_rejected")
    return path


def read_json(path, limit, *, missing=None):
    path = check_path(path)
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        return missing
    with os.fdopen(descriptor, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("runtime_file_must_be_regular")
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("runtime_file_too_large")
    return decode(raw)


@contextmanager
def write_lock(path):
    # ZoeOS's Linux/macOS hosts use an OS lock shared by threads and processes.
    # Locks are separate from the replaced JSON inode and are never unlinked.
    try:
        import fcntl
    except ImportError as exc:
        raise ValueError("runtime_writes_require_posix_locking") from exc
    path = check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = check_path(path.with_name(path.name + ".lock"))
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "a+b") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("runtime_lock_must_be_regular")
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def atomic_write(path, raw):
    """Caller holds write_lock; only the configured runtime file is replaced."""
    path = check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        check_path(path)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
