"""Finite lock acquisition compatible with the existing Evolution journal writer."""
from contextlib import contextmanager
import os
from pathlib import Path
import stat
import time

from skills.evolution.runtime_store import check_path


@contextmanager
def journal_lock(path, *, timeout_seconds):
    """Lock the journal's existing sibling lock inode, never the replaced JSON.

    Host callers acquire host, executor-handoff, then journal locks in that order.
    This helper never invokes a journal writer while the journal lock is held.
    """
    try:
        import fcntl
    except ImportError as exc:
        raise ValueError("runtime_writes_require_posix_locking") from exc
    path = check_path(Path(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = check_path(path.with_name(path.name + ".lock"))
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "a+b") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("runtime_lock_must_be_regular")
        deadline = time.monotonic() + timeout_seconds
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as exc:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ValueError("evolution_journal_lock_timeout") from exc
                time.sleep(min(.01, remaining))
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
