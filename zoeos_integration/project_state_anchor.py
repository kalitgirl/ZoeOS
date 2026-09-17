"""Deterministic, read-only project-state anchoring for ZoeOS safe-step review."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Any, Mapping

SNAPSHOT_SCHEMA = "zoeos.project-state-anchor.v1"
DELTA_SCHEMA = "zoeos.project-state-delta.v1"
EXPECTED_REPOSITORY = "kalitgirl/ZoeOS"
ALLOWED_STABLE_SCHEMAS = {"zoeos.stable-maintenance-step.v1", "zoeos.stable-step.v1"}
HEX40_OR_64 = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
IGNORED_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"})
IGNORED_FILES = frozenset({".DS_Store"})


class ProjectStateAnchorError(ValueError):
    """The requested state cannot be verified safely."""


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ProjectStateAnchorError("state_not_canonical_json") from exc


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _authority(mode: str) -> dict[str, Any]:
    return {
        "mode": mode,
        "may_execute_commands": False,
        "may_edit_files": False,
        "may_persist_memory": False,
        "may_stage_or_push": False,
        "may_merge": False,
        "may_promote": False,
    }


def _safe_relative(value: Any, label: str) -> PurePosixPath:
    if type(value) is not str:
        raise ProjectStateAnchorError(f"{label}_path_must_be_safe_relative")
    raw = value
    if not raw or raw != raw.strip() or "\\" in raw or any(ord(ch) < 32 for ch in raw):
        raise ProjectStateAnchorError(f"{label}_path_must_be_safe_relative")
    path = PurePosixPath(raw)
    if path.is_absolute() or raw != path.as_posix() or any(part in ("", ".", "..") for part in raw.split("/")):
        raise ProjectStateAnchorError(f"{label}_path_must_be_safe_relative")
    return path


def _regular_file(root: Path, relative: PurePosixPath, label: str) -> Path:
    current = root
    for index, part in enumerate(relative.parts):
        current = current / part
        try:
            info = current.lstat()
        except OSError as exc:
            raise ProjectStateAnchorError(f"{label}_unreadable") from exc
        if stat.S_ISLNK(info.st_mode):
            raise ProjectStateAnchorError(f"{label}_symlink_rejected:{relative.as_posix()}")
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise ProjectStateAnchorError(f"{label}_path_component_not_directory")
        if index == len(relative.parts) - 1 and not stat.S_ISREG(info.st_mode):
            raise ProjectStateAnchorError(f"{label}_not_regular_file")
    return current


def _checksum_entry(checksum_path: Path, artifact_name: str) -> str:
    try:
        lines = checksum_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ProjectStateAnchorError("stable_checksum_unreadable") from exc
    matches: list[str] = []
    for raw in lines:
        parts = raw.strip().split()
        if len(parts) == 2 and parts[1].lstrip("*") == artifact_name:
            matches.append(parts[0])
    if len(matches) != 1:
        raise ProjectStateAnchorError("stable_checksum_entry_missing_or_ambiguous")
    digest = matches[0]
    if HEX64.fullmatch(digest) is None:
        raise ProjectStateAnchorError("stable_checksum_digest_invalid")
    return digest


def _verify_stable(root: Path, stable_artifact: str, stable_checksum: str) -> tuple[str, str, str, str, str]:
    artifact_rel = _safe_relative(stable_artifact, "stable_artifact")
    checksum_rel = _safe_relative(stable_checksum, "stable_checksum")
    artifact_path = _regular_file(root, artifact_rel, "stable_artifact")
    checksum_path = _regular_file(root, checksum_rel, "stable_checksum")
    try:
        data = artifact_path.read_bytes()
    except OSError as exc:
        raise ProjectStateAnchorError("stable_artifact_unreadable") from exc
    actual = hashlib.sha256(data).hexdigest()
    if actual != _checksum_entry(checksum_path, artifact_path.name):
        raise ProjectStateAnchorError("stable_artifact_checksum_mismatch")
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProjectStateAnchorError("stable_artifact_invalid_json") from exc
    if type(payload) is not dict:
        raise ProjectStateAnchorError("stable_artifact_must_be_object")
    if payload.get("schema") not in ALLOWED_STABLE_SCHEMAS:
        raise ProjectStateAnchorError("stable_artifact_schema_unsupported")
    if payload.get("repository") != EXPECTED_REPOSITORY:
        raise ProjectStateAnchorError("stable_artifact_repository_mismatch")
    version = payload.get("version")
    if type(version) is not str or not version or version != version.strip():
        raise ProjectStateAnchorError("stable_artifact_version_missing")
    return version, EXPECTED_REPOSITORY, actual, artifact_rel.as_posix(), checksum_rel.as_posix()


def _scan(root: Path, max_files: int, max_total_bytes: int) -> tuple[list[dict[str, Any]], int]:
    if type(max_files) is not int or max_files < 1:
        raise ProjectStateAnchorError("max_files_invalid")
    if type(max_total_bytes) is not int or max_total_bytes < 1:
        raise ProjectStateAnchorError("max_total_bytes_invalid")
    records: list[dict[str, Any]] = []
    total = 0

    def walk(directory: Path) -> None:
        nonlocal total
        try:
            entries = sorted(directory.iterdir(), key=lambda item: item.name)
        except OSError as exc:
            raise ProjectStateAnchorError("project_directory_unreadable") from exc
        for path in entries:
            rel = path.relative_to(root).as_posix()
            try:
                info = path.lstat()
            except OSError as exc:
                raise ProjectStateAnchorError(f"project_path_unreadable:{rel}") from exc
            if stat.S_ISLNK(info.st_mode):
                raise ProjectStateAnchorError(f"project_symlink_rejected:{rel}")
            if stat.S_ISDIR(info.st_mode):
                if path.name not in IGNORED_DIRS:
                    walk(path)
                continue
            if path.name in IGNORED_FILES:
                continue
            if not stat.S_ISREG(info.st_mode):
                raise ProjectStateAnchorError(f"project_nonregular_path_rejected:{rel}")
            if len(records) >= max_files:
                raise ProjectStateAnchorError("project_file_limit_exceeded")
            try:
                data = path.read_bytes()
            except OSError as exc:
                raise ProjectStateAnchorError(f"project_file_unreadable:{rel}") from exc
            total += len(data)
            if total > max_total_bytes:
                raise ProjectStateAnchorError("project_total_bytes_limit_exceeded")
            records.append({"path": rel, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})

    walk(root)
    records.sort(key=lambda item: item["path"])
    return records, total


def _without_fingerprint(value: Mapping[str, Any]) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key != "fingerprint_sha256"}


def _validate_snapshot(snapshot: Mapping[str, Any]) -> None:
    if not isinstance(snapshot, Mapping) or snapshot.get("schema") != SNAPSHOT_SCHEMA:
        raise ProjectStateAnchorError("snapshot_schema_mismatch")
    expected = snapshot.get("fingerprint_sha256")
    if type(expected) is not str or HEX64.fullmatch(expected) is None:
        raise ProjectStateAnchorError("snapshot_fingerprint_invalid")
    if _fingerprint(_without_fingerprint(snapshot)) != expected:
        raise ProjectStateAnchorError("snapshot_fingerprint_mismatch")
    if snapshot.get("stable_repository") != EXPECTED_REPOSITORY:
        raise ProjectStateAnchorError("snapshot_repository_mismatch")
    files = snapshot.get("files")
    if type(files) is not list:
        raise ProjectStateAnchorError("snapshot_files_must_be_array")
    paths: list[str] = []
    for item in files:
        if type(item) is not dict:
            raise ProjectStateAnchorError("snapshot_file_entry_must_be_object")
        path = item.get("path")
        _safe_relative(path, "snapshot_file")
        digest = item.get("sha256")
        size = item.get("size")
        if type(digest) is not str or HEX64.fullmatch(digest) is None:
            raise ProjectStateAnchorError("snapshot_file_digest_invalid")
        if type(size) is not int or size < 0:
            raise ProjectStateAnchorError("snapshot_file_size_invalid")
        paths.append(path)
    if paths != sorted(paths) or len(paths) != len(set(paths)):
        raise ProjectStateAnchorError("snapshot_files_not_unique_sorted")
    if snapshot.get("file_count") != len(files):
        raise ProjectStateAnchorError("snapshot_file_count_mismatch")
    if snapshot.get("total_bytes") != sum(item["size"] for item in files):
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
    root = Path(project_root)
    try:
        root_info = root.lstat()
    except OSError as exc:
        raise ProjectStateAnchorError("project_root_unreadable") from exc
    if stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
        raise ProjectStateAnchorError("project_root_must_be_regular_directory")
    commit = current_repository_commit_sha
    if type(commit) is not str or HEX40_OR_64.fullmatch(commit) is None:
        raise ProjectStateAnchorError("current_repository_commit_sha_invalid")
    version, repository, stable_digest, artifact_rel, checksum_rel = _verify_stable(root, stable_artifact, stable_checksum)
    files, total = _scan(root, max_files, max_total_bytes)
    tree_fingerprint = _fingerprint(files)
    result: dict[str, Any] = {
        "schema": SNAPSHOT_SCHEMA,
        "stable_version": version,
        "stable_repository": repository,
        "stable_artifact": artifact_rel,
        "stable_checksum": checksum_rel,
        "stable_artifact_sha256": stable_digest,
        "current_repository_commit_sha": commit,
        "repository_commit_role": "external_reference_only",
        "repository_commit_matches_tree_verified": False,
        "repository_head_is_separate_from_stable_release_identity": True,
        "file_count": len(files),
        "total_bytes": total,
        "tree_fingerprint_sha256": tree_fingerprint,
        "files": files,
        "next_safe_action": "retain_anchor_for_review_only_next_step",
        "learning_hook": {
            "evidence_kind": "project_state_anchor",
            "evidence_id": f"project-state:{tree_fingerprint[:24]}",
            "reusable_rule": "Bind later safe-step preparation to the verified stable artifact and exact inspected-tree fingerprint; review any delta first.",
            "persistence_authority": False,
        },
        "authority": _authority("read_only_inspection"),
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result


def diff_project_states(previous: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    _validate_snapshot(previous)
    _validate_snapshot(current)
    before_key = (previous.get("stable_repository"), previous.get("stable_version"), previous.get("stable_artifact_sha256"))
    after_key = (current.get("stable_repository"), current.get("stable_version"), current.get("stable_artifact_sha256"))
    if before_key != after_key:
        raise ProjectStateAnchorError("snapshot_stable_baseline_mismatch")
    before = {item["path"]: item for item in previous["files"]}
    after = {item["path"]: item for item in current["files"]}
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    modified = sorted(path for path in set(before) & set(after) if before[path] != after[path])
    changed = bool(added or removed or modified)
    result: dict[str, Any] = {
        "schema": DELTA_SCHEMA,
        "stable_repository": current["stable_repository"],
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
        "next_safe_action": "review_project_state_delta_before_next_step" if changed else "prepare_next_review_only_safe_step",
        "learning_hook": {
            "evidence_kind": "project_state_delta",
            "outcome": "review_required" if changed else "unchanged",
            "persistence_authority": False,
        },
        "authority": _authority("advisory_diff_only"),
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result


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
