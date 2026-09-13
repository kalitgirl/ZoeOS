from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Mapping
import hashlib
import json
import re

from .stable_baseline import resolve_verified_stable_baseline

SCHEMA = "zoeos.workspace-drift-snapshot.v1"
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class WorkspaceDriftSnapshotError(ValueError):
    pass


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _safe_relative_path(raw: Any) -> str:
    if not isinstance(raw, str):
        raise WorkspaceDriftSnapshotError("implementation_path_must_be_string")
    value = raw.strip()
    if not value or "\\" in value:
        raise WorkspaceDriftSnapshotError("implementation_path_invalid")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        raise WorkspaceDriftSnapshotError("implementation_path_must_be_relative")
    segments = value.split("/")
    if any(segment in ("", ".", "..") for segment in segments):
        raise WorkspaceDriftSnapshotError("implementation_path_traversal_rejected")
    normalized = PurePosixPath(value).as_posix()
    if normalized != value:
        raise WorkspaceDriftSnapshotError("implementation_path_not_canonical")
    return normalized


def _validated_bindings(raw: Any) -> dict[str, str]:
    if not isinstance(raw, Mapping) or not raw:
        raise WorkspaceDriftSnapshotError("implementation_files_sha256_missing")
    bindings: dict[str, str] = {}
    for raw_path, raw_digest in raw.items():
        path = _safe_relative_path(raw_path)
        digest = str(raw_digest or "").strip().lower()
        if not _HEX64_RE.fullmatch(digest):
            raise WorkspaceDriftSnapshotError(
                f"implementation_digest_invalid:{path}"
            )
        if path in bindings:
            raise WorkspaceDriftSnapshotError(
                f"implementation_path_duplicate:{path}"
            )
        bindings[path] = digest
    return dict(sorted(bindings.items()))


def _reject_symlink_chain(root: Path, relative_path: str) -> Path:
    current = root
    for segment in relative_path.split("/"):
        current = current / segment
        if current.is_symlink():
            raise WorkspaceDriftSnapshotError(
                f"implementation_path_symlink_rejected:{relative_path}"
            )
    return current


def inspect_bound_workspace(
    project_root: str | Path,
    implementation_files_sha256: Mapping[str, str],
) -> dict[str, Any]:
    """Compare stable-bound implementation files with the current workspace.

    This function is intentionally read-only. It performs no command execution,
    Git discovery, source edits, staging, pushes, merges, or release promotion.
    """
    root = Path(project_root)
    if not root.is_dir():
        raise WorkspaceDriftSnapshotError("project_root_missing")
    root_resolved = root.resolve()
    bindings = _validated_bindings(implementation_files_sha256)

    matched: list[dict[str, str]] = []
    drift: list[dict[str, str | None]] = []

    for relative_path, expected_digest in bindings.items():
        candidate = _reject_symlink_chain(root, relative_path)
        candidate_resolved = candidate.resolve(strict=False)
        try:
            candidate_resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise WorkspaceDriftSnapshotError(
                f"implementation_path_escape_rejected:{relative_path}"
            ) from exc

        if not candidate.exists():
            drift.append(
                {
                    "path": relative_path,
                    "status": "missing",
                    "expected_sha256": expected_digest,
                    "actual_sha256": None,
                }
            )
            continue
        if not candidate.is_file():
            raise WorkspaceDriftSnapshotError(
                f"implementation_path_not_regular_file:{relative_path}"
            )

        try:
            actual_digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        except OSError as exc:
            raise WorkspaceDriftSnapshotError(
                f"implementation_file_unreadable:{relative_path}"
            ) from exc

        if actual_digest == expected_digest:
            matched.append(
                {
                    "path": relative_path,
                    "sha256": actual_digest,
                }
            )
        else:
            drift.append(
                {
                    "path": relative_path,
                    "status": "digest_mismatch",
                    "expected_sha256": expected_digest,
                    "actual_sha256": actual_digest,
                }
            )

    evidence: dict[str, Any] = {
        "schema": SCHEMA,
        "bound_file_count": len(bindings),
        "matched_file_count": len(matched),
        "drift_file_count": len(drift),
        "matched": matched,
        "drift": drift,
    }
    evidence["fingerprint_sha256"] = _fingerprint(evidence)
    return evidence


def snapshot_workspace_against_stable(
    project_root: str | Path = ".",
    *,
    current_repository_commit_sha: str | None = None,
) -> dict[str, Any]:
    """Create a deterministic, read-only drift snapshot for the verified stable.

    The latest stable release is first resolved by ZoeOS's existing stable
    baseline verifier. Its stable artifact then supplies checksum-bound
    ``implementation_files_sha256`` bindings. The current workspace is compared
    byte-for-byte with those bindings without executing repository code.
    """
    root = Path(project_root)
    baseline = resolve_verified_stable_baseline(
        root,
        current_repository_commit_sha=current_repository_commit_sha,
    )
    artifact_rel = _safe_relative_path(baseline["latest_stable_artifact"])
    artifact_path = _reject_symlink_chain(root, artifact_rel)
    if not artifact_path.is_file():
        raise WorkspaceDriftSnapshotError("verified_stable_artifact_missing")

    try:
        artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceDriftSnapshotError(
            "verified_stable_artifact_unreadable"
        ) from exc
    if not isinstance(artifact, Mapping):
        raise WorkspaceDriftSnapshotError(
            "verified_stable_artifact_must_be_object"
        )

    workspace = inspect_bound_workspace(
        root,
        artifact.get("implementation_files_sha256"),
    )
    clean = workspace["drift_file_count"] == 0

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "latest_stable_version": baseline["latest_stable_version"],
        "stable_artifact": baseline["latest_stable_artifact"],
        "stable_artifact_sha256": baseline["artifact_sha256"],
        "stable_baseline_fingerprint_sha256": baseline["fingerprint_sha256"],
        "stable_lineage_fingerprint_sha256": baseline["stable_lineage"][
            "fingerprint_sha256"
        ],
        "current_repository_commit_sha": baseline.get(
            "current_repository_commit_sha"
        ),
        "workspace": workspace,
        "state": "clean" if clean else "drift_detected",
        "next_safe_action": (
            "prepare_narrow_candidate"
            if clean
            else "review_workspace_drift_before_candidate"
        ),
        "learning_hook": {
            "retain_success_evidence": [
                "stable_artifact_sha256",
                "stable_baseline_fingerprint_sha256",
                "workspace.fingerprint_sha256",
            ],
            "retain_failure_evidence": [
                "workspace.drift.path",
                "workspace.drift.status",
                "workspace.drift.expected_sha256",
                "workspace.drift.actual_sha256",
            ],
            "reusable_rule": (
                "Do not prepare a new self-build candidate on top of unexplained "
                "stable-bound workspace drift; review or explicitly reconcile it first."
            ),
        },
        "authority": {
            "mode": "advisory_inspection_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result
