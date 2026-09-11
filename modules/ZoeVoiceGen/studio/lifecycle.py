"""POSIX worker lifetime leases. Parent death kills the whole training group."""
from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time


def _lease(work: Path):
    if os.name != 'posix':
        raise RuntimeError('training_parent_guard_requires_posix')
    import fcntl
    handle = (Path(work) / 'worker.lock').open('a+b')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        handle.close()
        raise
    return handle


def wait_for_worker_release(work: Path, timeout: float = 5.0) -> None:
    """Do not reconcile a running old worker as idle or delete its files."""
    if not (Path(work) / 'worker.lock').exists():
        return
    deadline = time.monotonic() + timeout
    while True:
        try:
            handle = _lease(work)
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise ValueError('prior_training_worker_still_active') from None
            time.sleep(.025)
        else:
            handle.close()
            return


def launch_worker(command: list[str], work: Path, **kwargs) -> subprocess.Popen:
    lease = _lease(work)
    read_fd, write_fd = os.pipe()
    try:
        process = subprocess.Popen(
            [sys.executable, '-u', str(Path(__file__).resolve()), str(read_fd), '--', *command],
            pass_fds=(read_fd, lease.fileno()), start_new_session=True, **kwargs)
    except BaseException:
        os.close(write_fd)
        lease.close()
        raise
    finally:
        os.close(read_fd)
    process._zvg_parent_pipe = write_fd
    process._zvg_worker_lease = lease
    return process


def release_worker(process: subprocess.Popen) -> None:
    if process.poll() is None:
        raise RuntimeError('worker_must_stop_before_releasing_lease')
    if process.stdout:
        process.stdout.close()
    descriptor = getattr(process, '_zvg_parent_pipe', None)
    if descriptor is not None:
        os.close(descriptor)
        process._zvg_parent_pipe = None
    lease = getattr(process, '_zvg_worker_lease', None)
    if lease is not None:
        lease.close()
        process._zvg_worker_lease = None


def _watch_parent(descriptor: int) -> None:
    try:
        while os.read(descriptor, 1):
            pass
    finally:
        # This guard is the session/process-group leader. No persisted PID is
        # trusted, so PID reuse cannot cause an unrelated process to be killed.
        os.killpg(os.getpid(), signal.SIGKILL)


def main() -> int:
    descriptor = int(sys.argv[1])
    if os.name != 'posix' or os.getpgrp() != os.getpid() or sys.argv[2] != '--':
        raise RuntimeError('invalid_worker_parent_guard')
    threading.Thread(target=_watch_parent, args=(descriptor,), daemon=True).start()
    # Children do not inherit the lease or pipe descriptors, but remain in the
    # same process group so FFmpeg and other children stop with the guard.
    with subprocess.Popen(sys.argv[3:], close_fds=True) as child:
        return child.wait()


if __name__ == '__main__':
    raise SystemExit(main())
