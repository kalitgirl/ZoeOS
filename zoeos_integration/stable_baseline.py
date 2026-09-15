from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
import hashlib
import json
import re

SCHEMA = "zoeos.stable-baseline-resolution.v1"
_STABLE_SCHEMA = "zoeos.stable-step.v1"
_RELEASE_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")


class StableBaselineResolutionError(ValueError):
    pass


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _version_tuple(version: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", str(version or "").strip())
    if not match:
        raise StableBaselineResolutionError("stable_version_must_be_numeric_major_minor_patch")
    return tuple(int(part) for part in match.groups())


def _checksum_for(checksum_path: Path, artifact_name: str) -> str:
    try:
        lines = checksum_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise StableBaselineResolutionError("stable_checksum_unreadable") from exc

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
        raise StableBaselineResolutionError("stable_checksum_entry_missing_or_ambiguous")
    digest = matches[0]
    if not _HEX64_RE.fullmatch(digest):
        raise StableBaselineResolutionError("stable_checksum_digest_invalid")
    return digest


def _parse_reconciled_candidates(
    artifact: Mapping[str, Any], current_version: str
) -> list[dict[str, str]]:
    raw = artifact.get("stable_lineage_reconciled_candidates", [])
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise StableBaselineResolutionError("stable_lineage_reconciled_candidates_must_be_array")

    reconciled: list[dict[str, str]] = []
    seen: set[str] = set()
    current_tuple = _version_tuple(current_version)
    for item in raw:
        if not isinstance(item, Mapping):
            raise StableBaselineResolutionError("stable_lineage_reconciled_candidate_must_be_object")
        version = str(item.get("version") or "").strip()
        digest = str(item.get("artifact_sha256") or "").strip().lower()
        version_tuple = _version_tuple(version)
        if version_tuple >= current_tuple:
            raise StableBaselineResolutionError("stable_lineage_reconciled_candidate_must_be_older")
        if not _HEX64_RE.fullmatch(digest):
            raise StableBaselineResolutionError("stable_lineage_reconciled_candidate_digest_invalid")
        if version in seen:
            raise StableBaselineResolutionError("stable_lineage_reconciled_candidate_duplicate")
        seen.add(version)
        reconciled.append({"version": version, "artifact_sha256": digest})

    reconciled.sort(key=lambda item: _version_tuple(item["version"]))
    return reconciled


def _inspect_stable_candidate(release_dir: Path, version: str, root: Path) -> dict[str, Any] | None:
    artifact_name = f"ZoeOS_v{version}_stable_step.json"
    artifact_path = release_dir / artifact_name
    checksum_path = release_dir / "SHA256SUMS.txt"

    stable_shaped = (
        artifact_path.exists()
        or checksum_path.exists()
        or artifact_path.is_symlink()
        or checksum_path.is_symlink()
    )
    if not stable_shaped:
        return None
    if artifact_path.is_symlink() or checksum_path.is_symlink():
        raise StableBaselineResolutionError("stable_artifact_checksum_pair_not_regular_files")
    if not artifact_path.is_file() or not checksum_path.is_file():
        raise StableBaselineResolutionError("stable_artifact_checksum_pair_incomplete")

    try:
        artifact_bytes = artifact_path.read_bytes()
    except OSError as exc:
        raise StableBaselineResolutionError("stable_artifact_unreadable") from exc

    actual_digest = hashlib.sha256(artifact_bytes).hexdigest()
    expected_digest = _checksum_for(checksum_path, artifact_name)
    if actual_digest != expected_digest:
        raise StableBaselineResolutionError("stable_artifact_checksum_mismatch")

    try:
        artifact = json.loads(artifact_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StableBaselineResolutionError("stable_artifact_invalid_json") from exc
    if not isinstance(artifact, Mapping):
        raise StableBaselineResolutionError("stable_artifact_must_be_object")
    if artifact.get("schema") != _STABLE_SCHEMA:
        raise StableBaselineResolutionError("stable_artifact_schema_mismatch")
    if str(artifact.get("version") or "").strip() != version:
        raise StableBaselineResolutionError("stable_artifact_version_mismatch")

    predecessor_raw = artifact.get("stable_lineage_predecessor")
    predecessor = None
    if predecessor_raw not in (None, ""):
        predecessor = str(predecessor_raw).strip()
        predecessor_tuple = _version_tuple(predecessor)
        if predecessor_tuple >= _version_tuple(version):
            raise StableBaselineResolutionError("stable_lineage_predecessor_must_be_older")

    reconciled = _parse_reconciled_candidates(artifact, version)
    if predecessor is not None and any(item["version"] == predecessor for item in reconciled):
        raise StableBaselineResolutionError("stable_lineage_predecessor_cannot_be_reconciled_candidate")

    return {
        "version": version,
        "release_dir": release_dir.relative_to(root).as_posix(),
        "artifact": artifact_path.relative_to(root).as_posix(),
        "checksum_file": checksum_path.relative_to(root).as_posix(),
        "artifact_sha256": actual_digest,
        "stable_lineage_predecessor": predecessor,
        "stable_lineage_reconciled_candidates": reconciled,
    }


def _verify_lineage(
    latest: Mapping[str, Any],
    valid: list[dict[str, Any]],
    invalid: list[dict[str, str]],
) -> dict[str, Any]:
    """Verify the active predecessor chain and any explicit parallel-line reconciliation.

    A current release may reconcile verified candidates that are numerically
    between it and its declared predecessor only by naming each candidate and
    its exact verified artifact digest. This makes out-of-order stable-line
    integration explicit without rewriting historical artifacts or weakening
    the default no-skip rule.
    """
    valid_by_version = {item["version"]: item for item in valid}
    invalid_by_version = {item["version"]: item["reason"] for item in invalid}

    chain: list[dict[str, Any]] = []
    reconciled_evidence: list[dict[str, str]] = []
    seen: set[str] = set()
    current = dict(latest)
    external_anchor = None

    while True:
        version = current["version"]
        if version in seen:
            raise StableBaselineResolutionError(f"stable_lineage_cycle:{version}")
        seen.add(version)

        predecessor = current.get("stable_lineage_predecessor")
        reconciled = list(current.get("stable_lineage_reconciled_candidates") or [])
        chain.append({
            "version": version,
            "artifact_sha256": current["artifact_sha256"],
            "stable_lineage_predecessor": predecessor,
            "stable_lineage_reconciled_candidates": reconciled,
        })

        if predecessor is None:
            if reconciled:
                raise StableBaselineResolutionError(
                    f"stable_lineage_reconciliation_requires_predecessor:{version}"
                )
            break

        if predecessor in invalid_by_version:
            raise StableBaselineResolutionError(
                f"stable_lineage_referenced_invalid_predecessor:{predecessor}:{invalid_by_version[predecessor]}"
            )

        predecessor_tuple = _version_tuple(predecessor)
        current_tuple = _version_tuple(version)
        skipped_candidates = sorted(
            (
                item for item in valid
                if predecessor_tuple < _version_tuple(item["version"]) < current_tuple
            ),
            key=lambda item: _version_tuple(item["version"]),
        )
        skipped_by_version = {item["version"]: item for item in skipped_candidates}
        reconciled_by_version = {item["version"]: item for item in reconciled}

        undeclared = [
            item["version"] for item in skipped_candidates
            if item["version"] not in reconciled_by_version
        ]
        if undeclared:
            raise StableBaselineResolutionError(
                f"stable_lineage_skips_verified_candidate:{version}:{predecessor}:{undeclared[-1]}"
            )

        for declared_version, declaration in reconciled_by_version.items():
            candidate = skipped_by_version.get(declared_version)
            if candidate is None:
                if declared_version in invalid_by_version:
                    raise StableBaselineResolutionError(
                        f"stable_lineage_reconciles_invalid_candidate:{declared_version}:{invalid_by_version[declared_version]}"
                    )
                raise StableBaselineResolutionError(
                    f"stable_lineage_reconciled_candidate_not_intervening:{version}:{predecessor}:{declared_version}"
                )
            if candidate["artifact_sha256"] != declaration["artifact_sha256"]:
                raise StableBaselineResolutionError(
                    f"stable_lineage_reconciled_candidate_digest_mismatch:{declared_version}"
                )
            reconciled_evidence.append({
                "reconciled_by": version,
                "predecessor": predecessor,
                "version": declared_version,
                "artifact_sha256": declaration["artifact_sha256"],
            })

        next_candidate = valid_by_version.get(predecessor)
        if next_candidate is None:
            external_anchor = predecessor
            break
        current = dict(next_candidate)

    reconciled_evidence.sort(
        key=lambda item: (_version_tuple(item["reconciled_by"]), _version_tuple(item["version"]))
    )
    evidence: dict[str, Any] = {
        "continuity_verified": True,
        "chain": chain,
        "reconciled_parallel_candidates": reconciled_evidence,
        "external_predecessor_anchor": external_anchor,
        "latest_version": latest["version"],
    }
    evidence["fingerprint_sha256"] = _fingerprint(evidence)
    return evidence


def resolve_verified_stable_baseline(
    project_root: str | Path = ".",
    *,
    releases_dir: str = "releases",
    current_repository_commit_sha: str | None = None,
) -> dict[str, Any]:
    """Resolve the newest checksum-verified ZoeOS stable-step artifact.

    This function inspects files only. It never executes repository code or
    commands and never edits, stages, pushes, merges, or promotes anything.
    Repository HEAD evidence is deliberately kept separate from stable-release
    identity so verified post-release fixes can be preserved without pretending
    that HEAD itself is a packaged stable artifact.

    When the newest stable artifact declares a lineage predecessor, the resolver
    also walks that checksum-verified predecessor chain. A referenced malformed
    predecessor or an undeclared skipped verified candidate fails closed.
    Explicit reconciliation is allowed only for exact checksum-verified
    intervening candidates named by version and digest in the current artifact.
    """
    root = Path(project_root)
    release_root = root / releases_dir
    if not release_root.is_dir():
        raise StableBaselineResolutionError("releases_directory_missing")

    supplied_head = None
    if current_repository_commit_sha is not None:
        supplied_head = str(current_repository_commit_sha).strip().lower()
        if not _COMMIT_RE.fullmatch(supplied_head):
            raise StableBaselineResolutionError("current_repository_commit_sha_invalid")

    valid: list[dict[str, Any]] = []
    invalid: list[dict[str, str]] = []

    for release_dir in sorted(release_root.iterdir()):
        match = _RELEASE_RE.fullmatch(release_dir.name)
        if not match:
            continue
        version = ".".join(match.groups())
        if release_dir.is_symlink():
            invalid.append({"version": version, "reason": "stable_release_directory_symlink_rejected"})
            continue
        if not release_dir.is_dir():
            continue
        try:
            candidate = _inspect_stable_candidate(release_dir, version, root)
        except StableBaselineResolutionError as exc:
            invalid.append({"version": version, "reason": str(exc)})
            continue
        if candidate is not None:
            valid.append(candidate)

    if not valid:
        raise StableBaselineResolutionError("no_verified_stable_artifact_found")

    valid.sort(key=lambda item: _version_tuple(item["version"]))
    invalid.sort(key=lambda item: (_version_tuple(item["version"]), item["reason"]))
    latest = valid[-1]
    latest_tuple = _version_tuple(latest["version"])

    newer_invalid = [item for item in invalid if _version_tuple(item["version"]) > latest_tuple]
    if newer_invalid:
        item = newer_invalid[-1]
        raise StableBaselineResolutionError(
            f"newer_stable_candidate_invalid:{item['version']}:{item['reason']}"
        )

    lineage = _verify_lineage(latest, valid, invalid)
    ignored_older_invalid = [item for item in invalid if _version_tuple(item["version"]) < latest_tuple]
    result: dict[str, Any] = {
        "schema": SCHEMA,
        "latest_stable_version": latest["version"],
        "latest_stable_release_dir": latest["release_dir"],
        "latest_stable_artifact": latest["artifact"],
        "latest_stable_checksum_file": latest["checksum_file"],
        "artifact_sha256": latest["artifact_sha256"],
        "stable_lineage": lineage,
        "verified_stable_candidates": valid,
        "ignored_older_invalid_candidates": ignored_older_invalid,
        "current_repository_commit_sha": supplied_head,
        "repository_head_is_separate_from_stable_release_identity": True,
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
