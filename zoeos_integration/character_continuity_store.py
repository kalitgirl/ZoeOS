"""Private, trusted-host-owned persistent storage for Zoe's character Chronicles.

Never route these methods directly from model text or a public HTTP endpoint.
Only a host that has authenticated the owner and validated evidence may call
append(). Evolution's development/CI journals are intentionally untouched.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
from typing import Any
import fcntl

from .character_continuity import CharacterContinuity, ContinuityError, _canonical

MAX_BYTES = 2 * 1024 * 1024


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict:
    out = {}
    for key, value in pairs:
        if key in out:
            raise ContinuityError("chronicles_duplicate_json_key")
        out[key] = value
    return out


class CharacterContinuityStore:
    """Serialized, atomic replay-checked events under a trusted project root."""

    def __init__(self, project_root: str | Path) -> None:
        root = Path(project_root).resolve(strict=True)
        if not root.is_dir():
            raise ContinuityError("project_root_invalid")
        self.directory = root / ".zoeos_runtime" / "character"
        self.path = self.directory / "chronicles.json"
        self.lock_path = self.directory / ".chronicles.lock"

    def _prepare_directory(self) -> None:
        for directory in (self.directory.parent, self.directory):
            if directory.is_symlink():
                raise ContinuityError("chronicles_directory_symlink")
            directory.mkdir(mode=0o700, exist_ok=True)
            if not directory.is_dir() or directory.is_symlink():
                raise ContinuityError("chronicles_directory_invalid")

    def _lock(self) -> int:
        self._prepare_directory()
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.lock_path, flags, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ContinuityError("chronicles_lock_not_regular")
            fcntl.flock(fd, fcntl.LOCK_EX)
            return fd
        except Exception:
            os.close(fd)
            raise

    def _read_locked(self) -> CharacterContinuity:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(self.path, flags)
        except FileNotFoundError:
            return CharacterContinuity()
        try:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_size > MAX_BYTES:
                raise ContinuityError("chronicles_file_invalid")
            with os.fdopen(fd, "rb", closefd=False) as file:
                content = file.read(MAX_BYTES + 1)
            if len(content) > MAX_BYTES:
                raise ContinuityError("chronicles_file_too_large")
        finally:
            os.close(fd)
        try:
            record = json.loads(
                content.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys,
            )
        except (ValueError, UnicodeDecodeError) as exc:
            raise ContinuityError("chronicles_invalid_json") from exc
        return CharacterContinuity.from_export(record)

    def read(self) -> CharacterContinuity:
        fd = self._lock()
        try:
            return self._read_locked()
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def append(
        self, kind: str, payload: dict, *, owner_approved: bool = False,
        source: str = "trusted_host",
    ) -> dict:
        """Commit exactly one event and its resulting state as a transaction."""
        fd = self._lock()
        try:
            zoe = self._read_locked()
            event = zoe.apply(
                kind, payload, owner_approved=owner_approved, source=source,
            )
            data = _canonical(zoe.export()) + b"\n"
            if len(data) > MAX_BYTES:
                raise ContinuityError("chronicles_file_too_large")
            temp_fd, temp_path = tempfile.mkstemp(
                prefix=".chronicles-", suffix=".tmp", dir=self.directory,
            )
            try:
                os.fchmod(temp_fd, 0o600)
                with os.fdopen(temp_fd, "wb") as target:
                    target.write(data)
                    target.flush()
                    os.fsync(target.fileno())
                # Same-dir rename avoids partial journal replacement.
                os.replace(temp_path, self.path)
                dir_fd = os.open(self.directory, os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            finally:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
            return event
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
