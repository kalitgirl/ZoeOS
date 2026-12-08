"""Metadata-only Hub manifest collection; no weight downloads or licence approval."""
from __future__ import annotations

import hashlib
import re
from typing import Callable

MAX_FILES = 10000
MAX_GIT_BYTES = 2_000_000


def _hex(value, length):
    return isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{length}}}", value) is not None


def _path(value):
    return (isinstance(value, str) and bool(value) and "\\" not in value and "\x00" not in value
            and all(part not in ("", ".", "..") for part in value.split("/")))


def collect_manifest(model_id: str, revision: str, *,
                     read_git_file: Callable[[str], bytes] | None = None) -> dict:
    """Read public, revision-bound metadata; optional local reader supplies small Git files.

    LFS SHA-256 is a file digest; Git blob and Xet identifiers are not.
    Local Git bytes are checked against the upstream Git blob before deriving SHA-256.
    No credentials, remote code, or model downloads are requested.
    """
    if (not isinstance(model_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", model_id)
            or "--" in model_id or not _hex(revision, 40)):
        raise ValueError("Expected model ID and immutable revision")
    from huggingface_hub import HfApi, RepoFile, RepoFolder
    api = HfApi(endpoint="https://huggingface.co", token=False)
    info = api.model_info(model_id, revision=revision, token=False)
    if info.id != model_id or info.sha != revision:
        raise ValueError("Upstream repository identity mismatch")
    files, unresolved, seen = {}, {}, set()
    for entry in api.list_repo_tree(model_id, revision=revision, recursive=True, token=False):
        if isinstance(entry, RepoFolder):
            continue
        if not isinstance(entry, RepoFile) or not _path(entry.path) or entry.path in seen:
            raise ValueError("Invalid or duplicate upstream file entry")
        seen.add(entry.path)
        if len(seen) > MAX_FILES:
            raise ValueError("Upstream file limit exceeded")
        if type(entry.size) is not int or entry.size < 0:
            raise ValueError("Invalid upstream file size")
        if entry.lfs is not None:
            digest = entry.lfs.sha256
            if _hex(digest, 64) and entry.lfs.size == entry.size:
                files[entry.path] = digest
            else:
                unresolved[entry.path] = "invalid_lfs_metadata"
        elif read_git_file is None or entry.size > MAX_GIT_BYTES or not _hex(entry.blob_id, 40):
            unresolved[entry.path] = "git_bytes_required"
        else:
            try:
                raw = read_git_file(entry.path)
                if not isinstance(raw, bytes) or len(raw) != entry.size:
                    raise ValueError("Git byte size mismatch")
                blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
                if blob != entry.blob_id:
                    raise ValueError("Git blob mismatch")
                files[entry.path] = hashlib.sha256(raw).hexdigest()
            except (OSError, ValueError):
                unresolved[entry.path] = "git_bytes_unverified"
    return {"schema_version": 1, "model_id": model_id, "revision": revision,
            "complete": bool(seen) and not unresolved and len(files) == len(seen),
            "files": files, "unresolved": unresolved, "upstream_file_count": len(seen),
            "scope": "upstream_repository_tree_only", "component_dependencies_verified": False,
            "official_provenance_verified": False, "generation_ready": False}
