"""Content fingerprints for smoke-render evidence; no model or network access."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path


def fingerprint_file(path: Path) -> dict[str, str | int]:
    """Hash a local file in bounded memory; reject changes during the read."""
    target = Path(path).resolve(strict=True)
    digest = hashlib.sha256()
    with target.open("rb") as stream:
        before = os.fstat(stream.fileno())
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        after = os.fstat(stream.fileno())
    current = target.stat()
    def signature(stat):
        return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    if signature(before) != signature(after) or signature(after) != signature(current):
        raise RuntimeError("file changed while computing render fingerprint")
    return {"sha256": digest.hexdigest(), "size_bytes": after.st_size}


def capture_sources(reference: Path, driving: Path) -> dict[str, dict[str, str | int]]:
    return {
        "reference_image": fingerprint_file(reference),
        "driving_video": fingerprint_file(driving),
    }
