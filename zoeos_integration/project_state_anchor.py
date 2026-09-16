from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from typing import Any, Mapping

SNAPSHOT_SCHEMA = "zoeos.project-state-anchor.v1"
DELTA_SCHEMA = "zoeos.project-state-delta.v1"
_ALLOWED_STABLE_SCHEMAS = {
    "zoeos.stable-maintenance-step.v1",
    "zoeos.stable-step.v1",
}
_HEX40_OR_64 = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_DEFAULT_IGNORED_DIRS = frozenset({
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
})
_DEFAULT_IGNORED_FILES = frozenset({".DS_Store"})


class ProjectStateAnchorError(ValueError):
    pass


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _safe_relative_path(value: str, *, label: str) -> PurePosixPath:
    raw = str(value or "").strip()
    path = PurePosixPath(raw)
    if not raw or path.is_absolute() or ".." in path.parts or "." in path.parts:
        raise ProjectStateAnchorError(f"{label}_path_must_be_safe_relative")
    return path


def _ensure_no_symlink_chain(root: Path, relative: PurePosixPath, *, label: str) -> Path:
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ProjectStateAnchorError(f"{label}_symlink_rejected:{relative.as_posix()}")
    return current


def _checksum_for(checksum_path: Path, artifact_name: str) -> str:
    try:
        lines = checksum_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ProjectStateAnchorError("stable_checksum_unreadable") from exc

    matches: list[str] = []
    for raw in lines:
        parts = raw.strip().split()
        if len(parts) < 2:
            continue
        digest = parts[0].lower()
        filename = parts[-1].lstrip("*")
        if filename == artifact_name:
            matches.append(digest)
    if len(matches) != 1:
        raise ProjectStateAnchorError("stable_checksum_entry_missing_or_ambiguous")
    digest = matches[0]
    if not _HEX64.fullmatch(digest):
        raise ProjectStateAnchorError("stable_checksum_digest_invalid")
    return digest


def _verify_stable_binding(
    root: Path,
    stable_artifact: str,
    stable_checksum: str,
) -> tuple[str, str, str, str]:
    artifact_rel = _safe_relative_path(stable_artifact, label="stable_artifact")
    checksum_rel = _safe_relative_path(stable_checksum, label="stable_checksum")
    artifact_path = _ensure_no_symlink_chain(root, artifact_rel, label="stable_artifact")
    checksum_path = _ensure_no_symlink_chain(root, checksum_rel, label="stable_checksum")

    if not artifact_path.is_file() or not checksum_path.is_file():
        raise ProjectStateAnchorError("stable_artifact_checksum_pair_incomplete")
    try:
        artifact_bytes = artifact_path.read_bytes()
    except OSError as exc:
        raise ProjectStateAnchorError("stable_artifact_unreadable") from exc

    actual = hashlib.sha256(artifact_bytes).hexdigest()
    expected = _checksum_for(checksum_path, artifact_path.name)
    if actual != expected:
        raise ProjectStateAnchorError("stable_artifact_checksum_mismatch")

    try:
        artifact = json.loads(artifact_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProjectStateAnchorError("stable_artifact_invalid_json") from exc
    if not isinstance(artifact, Mapping):
        raise ProjectStateAnchorError("stable_artifact_must_be_object")
    if artifact.get("schema") not in _ALLOWED_STABLE_SCHEMAS:
        raise ProjectStateAnchorError("stable_artifact_schema_unsupported")
    version = str(artifact.get("version") or "").strip()
    if not version:
        raise ProjectStateAnchorError("stable_artifact_version_missing")
    return version, actual, artifact_rel.as_posix(), checksum_rel.as_posix()


def _scan_project(
    root: Path,
    *,
    max_files: int,
    max_total_bytes: int,
) -> tuple[list[dict[str, Any]], int]:
    if isinstance(max_files, bool) or not isinstance(max_files, int) or max_files < 1:
        raise ProjectStateAnchorError("max_files_invalid")
    if isinstance(max_total_bytes, bool) or not isinstance(max_total_bytes, int) or max_total_bytes < 1:
        raise ProjectStateAnchorError("max_total_bytes_invalid")

    records: list[dict[str, Any]] = []
    total_bytes = 0

    def walk(directory: Path) -> None:
        nonlocal total_bytes
        try:
            entries = sorted(directory.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            rel = directory.relative_to(root).as_posix() if directory != root else "."
            raise ProjectStateAnchorError(f"project_directory_unreadable:{rel}") from exc

        for path in entries:
            rel = path.relative_to(root).as_posix()
            if path.name in _DEFAULT_IGNORED_FILES:
                continue
            if path.is_symlink():
                raise ProjectStateAnchorError(f"project_symlink_rejected:{rel}")
            if path.is_dir():
                if path.name in _DEFAULT_IGNORED_DIRS:
                    continue
                walk(path)
                continue
            if not path.is_file():
                raise ProjectStateAnchorError(f"project_nonregular_path_rejected:{rel}")

            if len(records) >= max_files:
                raise ProjectStateAnchorError("project_file_limit_exceeded")
            try:
                data = path.read_bytes()
            except OSError as exc:
                raise ProjectStateAnchorError(f"project_file_unreadable:{rel}") from exc
            total_bytes += len(data)
            if total_bytes > max_total_bytes:
                raise ProjectStateAnchorError("project_total_bytes_limit_exceeded")
            records.append({
                "path": rel,
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            })

    walk(root)
    records.sort(key=lambda item: item["path"])
    return records, total_bytes


def _snapshot_without_fingerprint(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in snapshot.items() if key != "fingerprint_sha256"}


def _validate_snapshot(snapshot: Mapping[str, Any]) -> None:
    if not isinstance(snapshot, Mapping):
        raise ProjectStateAnchorError("snapshot_must_be_object")
    if snapshot.get("schema") != SNAPSHOT_SCHEMA:
        raise ProjectStateAnchorError("snapshot_schema_mismatch")
    expected = str(snapshot.get("fingerprint_sha256") or "").lower()
    if not _HEX64.fullmatch(expected):
        raise ProjectStateAnchorError("snapshot_fingerprint_invalid")
    actual = _fingerprint(_snapshot_without_fingerprint(snapshot))
    if actual != expected:
        raise ProjectStateAnchorError("snapshot_fingerprint_mismatch")
    files = snapshot.get("files")
    if not isinstance(files, list):
        raise ProjectStateAnchorError("snapshot_files_must_be_array")
    paths: list[str] = []
    for item in files:
        if not isinstance(item, Mapping):
            raise ProjectStateAnchorError("snapshot_file_entry_must_be_object")
        path = str(item.get("path") or "")
        _safe_relative_path(path, label="snapshot_file")
        digest = str(item.get("sha256") or "").lower()
        if not _HEX64.fullmatch(digest):
            raise ProjectStateAnchorError("snapshot_file_digest_invalid")
        size = item.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ProjectStateAnchorError("snapshot_file_size_invalid")
        paths.append(path)
    if paths != sorted(paths) or len(paths) != len(set(paths)):
        raise ProjectStateAnchorError("snapshot_files_not_unique_sorted")
    if snapshot.get("file_count") != len(files):
        raise ProjectStateAnchorError("snapshot_file_count_mismatch")
    if snapshot.get("total_bytes") != sum(int(item["size"]) for item in files):
        raise ProjectStateAnchorError("snapshot_total_bytes_mismatch")
    if snapshot.get("tree_fingerprint_sha256") != _fingerprint(files):
        raise ProjectStateAnchorError("snapshot_tree_fingerprint_mismatch")


def snapshot_project_state(
    project_root: str | Path,
    *,
    stable_artifact: str,
    stable_checksum: str,
    current_repository_commit_sha: str,
    max_files: int = 10_000,
    max_total_bytes: int = 100_000_000,
) -> dict[str, Any]:
    """Create a deterministic, read-only project-state anchor.

    The anchor binds a checksum-verified stable artifact to an explicitly
    supplied repository commit identity and to the actual regular-file bytes
    visible in the project tree. It does not execute project commands, mutate
    files, persist memory, access the network, or promote anything.
    """
    root = Path(project_root)
    if root.is_symlink() or not root.is_dir():
        raise ProjectStateAnchorError("project_root_must_be_regular_directory")

    commit = str(current_repository_commit_sha or "").strip().lower()
    if not _HEX40_OR_64.fullmatch(commit):
        raise ProjectStateAnchorError("current_repository_commit_sha_invalid")

    stable_version, stable_digest, artifact_rel, checksum_rel = _verify_stable_binding(
        root, stable_artifact, stable_checksum
    )
    files, total_bytes = _scan_project(
        root,
        max_files=max_files,
        max_total_bytes=max_total_bytes,
    )
    tree_fingerprint = _fingerprint(files)
    result: dict[str, Any] = {
        "schema": SNAPSHOT_SCHEMA,
        "stable_version": stable_version,
        "stable_artifact": artifact_rel,
        "stable_checksum": checksum_rel,
        "stable_artifact_sha256": stable_digest,
        "current_repository_commit_sha": commit,
        "repository_head_is_separate_from_stable_release_identity": True,
        "file_count": len(files),
        "total_bytes": total_bytes,
        "tree_fingerprint_sha256": tree_fingerprint,
        "files": files,
        "next_safe_action": "retain_anchor_for_review_only_next_step",
        "learning_hook": {
            "evidence_kind": "project_state_anchor",
            "evidence_id": f"project-state:{tree_fingerprint[:24]}",
            "rule": "Bind future safe-step preparation to both the verified stable artifact and the exact inspected project-state fingerprint.",
            "persistence_authority": False,
        },
        "authority": {
            "mode": "read_only_inspection",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_persist_memory": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result


def diff_project_states(
    previous: Mapping[str, Any],
    current: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare two verified project-state anchors without mutating either."""
    _validate_snapshot(previous)
    _validate_snapshot(current)

    previous_key = (
        previous.get("stable_version"),
        previous.get("stable_artifact_sha256"),
    )
    current_key = (
        current.get("stable_version"),
        current.get("stable_artifact_sha256"),
    )
    if previous_key != current_key:
        raise ProjectStateAnchorError("snapshot_stable_baseline_mismatch")

    before = {item["path"]: item for item in previous["files"]}
    after = {item["path"]: item for item in current["files"]}
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(
        path for path in set(before) & set(after)
        if before[path]["sha256"] != after[path]["sha256"]
        or before[path]["size"] != after[path]["size"]
    )
    changed = bool(added or removed or modified)
    payload: dict[str, Any] = {
        "schema": DELTA_SCHEMA,
        "stable_version": current["stable_version"],
        "stable_artifact_sha256": current["stable_artifact_sha256"],
        "from_project_state_fingerprint": previous["fingerprint_sha256"],
        "to_project_state_fingerprint": current["fingerprint_sha256"],
        "from_repository_commit_sha": previous["current_repository_commit_sha"],
        "to_repository_commit_sha": current["current_repository_commit_sha"],
        "added": added,
        "removed": removed,
        "modified": modified,
        "change_count": len(added) + len(removed) + len(modified),
        "next_safe_action": (
            "review_project_state_delta_before_next_step"
            if changed
            else "prepare_next_review_only_safe_step"
        ),
        "learning_hook": {
            "evidence_kind": "project_state_delta",
            "outcome": "review_required" if changed else "unchanged",
            "rule": "Do not treat repository HEAD as stable merely because its files are inspectable; review any anchored delta before preparing the next step.",
            "persistence_authority": False,
        },
        "authority": {
            "mode": "advisory_diff_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_persist_memory": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    payload["fingerprint_sha256"] = _fingerprint(payload)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a read-only ZoeOS project-state anchor")
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--stable-artifact", required=True)
    parser.add_argument("--stable-checksum", required=True)
    parser.add_argument("--current-commit", required=True)
    parser.add_argument("--max-files", type=int, default=10_000)
    parser.add_argument("--max-total-bytes", type=int, default=100_000_000)
    args = parser.parse_args(argv)
    try:
        result = snapshot_project_state(
            args.project_root,
            stable_artifact=args.stable_artifact,
            stable_checksum=args.stable_checksum,
            current_repository_commit_sha=args.current_commit,
            max_files=args.max_files,
            max_total_bytes=args.max_total_bytes,
        )
    except ProjectStateAnchorError as exc:
        print(json.dumps({"state": "blocked", "reason": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
