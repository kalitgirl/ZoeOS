"""Recheck staged artifact bytes before no-clobber publication."""
import hashlib
import os
import re
import stat


def verify_staged_artifact(staged, telemetry):
    if (not isinstance(telemetry, dict)
            or telemetry.get("scope") != "executor_wall_time_and_artifact"
            or telemetry.get("generation_ready") is not False
            or not isinstance(telemetry.get("artifact_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", telemetry["artifact_sha256"])
            or type(telemetry.get("artifact_bytes")) is not int
            or telemetry["artifact_bytes"] <= 0):
        raise ValueError("Invalid worker artifact telemetry")
    fd = os.open(staged, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != telemetry["artifact_bytes"]:
            raise ValueError("Staged artifact size or type mismatch")
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        after = os.fstat(stream.fileno())
        current = os.stat(staged, follow_symlinks=False)
        def identity(s):
            return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        if identity(before) != identity(after) or identity(after) != identity(current):
            raise ValueError("Staged artifact changed during verification")
        if digest.hexdigest() != telemetry["artifact_sha256"]:
            raise ValueError("Staged artifact digest mismatch")
