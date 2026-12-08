"""Offline snapshot integrity against independently supplied expected file digests."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat


def _hex(value, length):
    return isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{length}}}", value) is not None


def _relative(value):
    return (isinstance(value, str) and value and "\\" not in value and "\x00" not in value
            and not PurePosixPath(value).is_absolute()
            and all(part not in ("", ".", "..") for part in value.split("/")))


def inspect_snapshot(cache_root: Path, model_id: str, revision: str, expected: dict) -> dict:
    """Check the exact snapshot tree, allowing only normal HF blob-file links.

    Expected SHA-256 values must come from a separate trusted manifest. This
    function neither authenticates that manifest nor proves what a loader used.
    """
    report = {"scope": "local_snapshot_integrity", "model_id": model_id,
              "revision": revision, "status": "blocked", "reason": None,
              "files_checked": 0, "bytes_match_expected": False,
              "official_provenance_verified": False, "loaded_revision_verified": False,
              "generation_ready": False, "state_modified": False}
    try:
        if (not isinstance(model_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", model_id)
                or "--" in model_id or not _hex(revision, 40)):
            raise ValueError("invalid_model_or_revision")
        if (not isinstance(expected, dict) or not expected or len(expected) > 10000
                or any(not _relative(name) or not _hex(digest, 64) for name, digest in expected.items())):
            raise ValueError("invalid_expected_manifest")
        root = Path(cache_root).resolve(strict=True)
        repo = root / ("models--" + model_id.replace("/", "--"))
        snapshot = repo / "snapshots" / revision
        blobs = repo / "blobs"
        for directory in (repo, snapshot.parent, snapshot):
            if directory.is_symlink() or not directory.is_dir():
                raise ValueError("invalid_snapshot_directory")
        observed = set()
        for directory, dirs, files in os.walk(snapshot, followlinks=False):
            folder = Path(directory)
            if any((folder / name).is_symlink() for name in dirs):
                raise ValueError("linked_snapshot_directory")
            for name in files:
                relative = (folder / name).relative_to(snapshot).as_posix()
                if relative not in expected:
                    raise ValueError("unexpected_snapshot_file")
                observed.add(relative)
        if observed != set(expected):
            raise ValueError("missing_snapshot_file")
        for name, wanted in sorted(expected.items()):
            source = snapshot / name
            resolved = source.resolve(strict=True)
            if source.is_symlink():
                if blobs.is_symlink() or resolved.parent != blobs or not resolved.is_file():
                    raise ValueError("invalid_blob_link")
            elif resolved != source:
                raise ValueError("unexpected_resolved_path")
            digest = hashlib.sha256()
            if not stat.S_ISREG(resolved.stat().st_mode):
                raise ValueError("not_regular_file")
            with resolved.open("rb") as stream:
                before = os.fstat(stream.fileno())
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
                after = os.fstat(stream.fileno())
                if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                    raise ValueError("file_changed_during_hash")
            if digest.hexdigest() != wanted:
                raise ValueError("file_digest_mismatch")
            report["files_checked"] += 1
        report.update(status="matched", bytes_match_expected=True)
    except (OSError, ValueError, RuntimeError) as exc:
        report["reason"] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
    return report
