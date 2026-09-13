from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any, Mapping
import argparse
import hashlib
import json
import re
import stat
import sys

CONTRACT_SCHEMA = "zoeos.stable-publication-contract.v1"
EVIDENCE_SCHEMA = "zoeos.stable-publication-contract-evidence.v1"
NUMERIC_ARTIFACT_SCHEMA = "zoeos.stable-step.v1"
MAINTENANCE_ARTIFACT_SCHEMA = "zoeos.stable-maintenance-step.v1"
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_NUMERIC_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_MAINTENANCE_VERSION_RE = re.compile(r"^(\d+\.\d+\.\d+)-p([1-9]\d*)$")


class StablePublicationContractError(ValueError):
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


def _safe_relative_path(value: Any) -> PurePosixPath:
    raw = str(value or "").strip()
    if not raw:
        raise StablePublicationContractError("path_missing")
    if "\\" in raw:
        raise StablePublicationContractError("path_must_use_posix_separators")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise StablePublicationContractError("absolute_path_rejected")
    if raw != path.as_posix() or any(part in ("", ".", "..") for part in path.parts):
        raise StablePublicationContractError("noncanonical_or_traversal_path_rejected")
    return path


def _read_regular_file(root: Path, relative: PurePosixPath) -> bytes:
    root = Path(root)
    current = root
    for index, part in enumerate(relative.parts):
        current = current / part
        try:
            info = current.lstat()
        except OSError as exc:
            raise StablePublicationContractError(
                f"referenced_file_missing:{relative.as_posix()}"
            ) from exc
        if stat.S_ISLNK(info.st_mode):
            raise StablePublicationContractError(
                f"symlink_rejected:{relative.as_posix()}"
            )
        if index < len(relative.parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise StablePublicationContractError(
                f"path_component_not_directory:{relative.as_posix()}"
            )
        if index == len(relative.parts) - 1 and not stat.S_ISREG(info.st_mode):
            raise StablePublicationContractError(
                f"referenced_path_not_regular_file:{relative.as_posix()}"
            )
    try:
        return current.read_bytes()
    except OSError as exc:
        raise StablePublicationContractError(
            f"referenced_file_unreadable:{relative.as_posix()}"
        ) from exc


def _checksum_entry(root: Path, artifact_path: PurePosixPath) -> str:
    checksum_path = artifact_path.parent / "SHA256SUMS.txt"
    checksum_bytes = _read_regular_file(root, checksum_path)
    try:
        lines = checksum_bytes.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise StablePublicationContractError("checksum_file_not_utf8") from exc

    matches: list[str] = []
    for line in lines:
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        digest = parts[0].lower()
        filename = parts[-1].lstrip("*")
        if filename == artifact_path.name:
            matches.append(digest)

    if len(matches) != 1:
        raise StablePublicationContractError(
            f"checksum_entry_missing_or_ambiguous:{artifact_path.as_posix()}"
        )
    digest = matches[0]
    if not _HEX64_RE.fullmatch(digest):
        raise StablePublicationContractError(
            f"checksum_digest_invalid:{artifact_path.as_posix()}"
        )
    return digest


def _verify_artifact_entry(
    root: Path,
    entry: Mapping[str, Any],
    *,
    expected_kind: str,
    numeric_version: str,
) -> dict[str, str]:
    if not isinstance(entry, Mapping):
        raise StablePublicationContractError("publication_entry_must_be_object")

    kind = str(entry.get("kind") or "").strip()
    version = str(entry.get("version") or "").strip()
    digest = str(entry.get("artifact_sha256") or "").strip().lower()
    artifact_path = _safe_relative_path(entry.get("artifact"))

    if kind != expected_kind:
        raise StablePublicationContractError(f"publication_entry_kind_mismatch:{version}")
    if not _HEX64_RE.fullmatch(digest):
        raise StablePublicationContractError(f"publication_entry_digest_invalid:{version}")

    if expected_kind == "numeric_stable":
        if not _NUMERIC_VERSION_RE.fullmatch(version):
            raise StablePublicationContractError("numeric_stable_version_invalid")
        if version != numeric_version:
            raise StablePublicationContractError("numeric_stable_version_mismatch")
        expected_path = PurePosixPath(
            f"releases/v{version}/ZoeOS_v{version}_stable_step.json"
        )
        expected_schema = NUMERIC_ARTIFACT_SCHEMA
    else:
        match = _MAINTENANCE_VERSION_RE.fullmatch(version)
        if not match or match.group(1) != numeric_version:
            raise StablePublicationContractError(
                f"maintenance_version_not_rooted_in_numeric_stable:{version}"
            )
        expected_path = PurePosixPath(
            f"releases/v{version}/ZoeOS_v{version}_stable_step.json"
        )
        expected_schema = MAINTENANCE_ARTIFACT_SCHEMA

    if artifact_path != expected_path:
        raise StablePublicationContractError(
            f"publication_entry_artifact_path_mismatch:{version}"
        )

    artifact_bytes = _read_regular_file(root, artifact_path)
    actual_digest = hashlib.sha256(artifact_bytes).hexdigest()
    if actual_digest != digest:
        raise StablePublicationContractError(
            f"publication_entry_artifact_digest_mismatch:{version}"
        )

    checksum_digest = _checksum_entry(root, artifact_path)
    if checksum_digest != digest:
        raise StablePublicationContractError(
            f"publication_entry_checksum_mismatch:{version}"
        )

    try:
        payload = json.loads(artifact_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StablePublicationContractError(
            f"publication_entry_artifact_invalid_json:{version}"
        ) from exc
    if not isinstance(payload, Mapping):
        raise StablePublicationContractError(
            f"publication_entry_artifact_must_be_object:{version}"
        )
    if payload.get("schema") != expected_schema:
        raise StablePublicationContractError(
            f"publication_entry_artifact_schema_mismatch:{version}"
        )
    if str(payload.get("version") or "").strip() != version:
        raise StablePublicationContractError(
            f"publication_entry_artifact_version_mismatch:{version}"
        )

    return {
        "kind": kind,
        "version": version,
        "artifact": artifact_path.as_posix(),
        "artifact_sha256": digest,
    }


def _validate_policy(policy: Any) -> dict[str, str]:
    if not isinstance(policy, Mapping):
        raise StablePublicationContractError("publication_policy_must_be_object")
    normalized = {
        "history_mode": str(policy.get("history_mode") or "").strip(),
        "snapshot_mode": str(policy.get("snapshot_mode") or "").strip(),
        "numeric_successor_gate": str(
            policy.get("numeric_successor_gate") or ""
        ).strip(),
        "authority": str(policy.get("authority") or "").strip(),
    }
    required = {
        "history_mode": "append_only",
        "snapshot_mode": "immutable_per_step",
        "numeric_successor_gate": "explicit_review_after_contract_validation",
        "authority": "advisory_only",
    }
    if normalized != required:
        raise StablePublicationContractError("publication_policy_not_fail_closed")
    return normalized


def verify_publication_contract(
    root: str | Path,
    contract_path: str | PurePosixPath,
) -> dict[str, Any]:
    root_path = Path(root)
    relative_contract = _safe_relative_path(contract_path)
    raw = _read_regular_file(root_path, relative_contract)
    try:
        contract = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StablePublicationContractError("contract_invalid_json") from exc
    if not isinstance(contract, Mapping):
        raise StablePublicationContractError("contract_must_be_object")
    if contract.get("schema") != CONTRACT_SCHEMA:
        raise StablePublicationContractError("contract_schema_mismatch")

    contract_id = str(contract.get("contract_id") or "").strip()
    numeric_entry = contract.get("numeric_stable")
    if not isinstance(numeric_entry, Mapping):
        raise StablePublicationContractError("numeric_stable_entry_missing")
    numeric_version = str(numeric_entry.get("version") or "").strip()
    if not _NUMERIC_VERSION_RE.fullmatch(numeric_version):
        raise StablePublicationContractError("numeric_stable_version_invalid")

    policy = _validate_policy(contract.get("publication_policy"))
    verified_numeric = _verify_artifact_entry(
        root_path,
        numeric_entry,
        expected_kind="numeric_stable",
        numeric_version=numeric_version,
    )

    raw_chain = contract.get("maintenance_chain", [])
    if not isinstance(raw_chain, list):
        raise StablePublicationContractError("maintenance_chain_must_be_array")

    verified_chain: list[dict[str, str]] = []
    seen_versions: set[str] = set()
    expected_patch = 1
    for entry in raw_chain:
        verified = _verify_artifact_entry(
            root_path,
            entry,
            expected_kind="maintenance",
            numeric_version=numeric_version,
        )
        match = _MAINTENANCE_VERSION_RE.fullmatch(verified["version"])
        assert match is not None
        patch = int(match.group(2))
        if patch != expected_patch:
            raise StablePublicationContractError(
                f"maintenance_chain_not_contiguous:expected_p{expected_patch}:got_p{patch}"
            )
        if verified["version"] in seen_versions:
            raise StablePublicationContractError(
                f"maintenance_chain_duplicate:{verified['version']}"
            )
        seen_versions.add(verified["version"])
        verified_chain.append(verified)
        expected_patch += 1

    evidence: dict[str, Any] = {
        "schema": EVIDENCE_SCHEMA,
        "contract_id": contract_id,
        "contract_path": relative_contract.as_posix(),
        "contract_sha256": hashlib.sha256(raw).hexdigest(),
        "numeric_stable": verified_numeric,
        "maintenance_chain": verified_chain,
        "maintenance_count": len(verified_chain),
        "publication_policy": policy,
        "status": "verified",
        "authority": {
            "may_edit_files": False,
            "may_execute_commands": False,
            "may_merge": False,
            "may_promote": False,
            "may_stage_or_push": False,
        },
        "learning_hook": {
            "observed_state": "explicit_append_only_contract_verified",
            "reusable_rules": [
                "Treat checksum-bound historical release evidence as immutable.",
                "Advance publication metadata by adding a new contract snapshot, never by rewriting an older bound snapshot.",
                "Require exact artifact and SHA-256 binding for numeric stable and every maintenance step before preparing a numeric successor.",
            ],
            "next_safe_action": "prepare_numeric_successor_contract_candidate_for_review",
        },
    }
    evidence["fingerprint_sha256"] = _fingerprint(evidence)
    return evidence


def _error_evidence(exc: StablePublicationContractError) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "schema": EVIDENCE_SCHEMA,
        "status": "rejected",
        "reason": str(exc),
        "authority": {
            "may_edit_files": False,
            "may_execute_commands": False,
            "may_merge": False,
            "may_promote": False,
            "may_stage_or_push": False,
        },
        "learning_hook": {
            "observed_state": "contract_validation_failed",
            "reusable_rules": [
                "Do not prepare or publish a successor when the explicit publication contract cannot be verified.",
                "Retain the rejection reason as bounded evidence for the next planning pass.",
            ],
            "next_safe_action": "review_publication_contract_evidence",
        },
    }
    evidence["fingerprint_sha256"] = _fingerprint(evidence)
    return evidence


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify an immutable ZoeOS stable publication contract snapshot."
    )
    parser.add_argument("--root", default=".")
    parser.add_argument(
        "--contract",
        default="zoeos_integration/STABLE_PUBLICATION_CONTRACT_V0940P2.json",
    )
    args = parser.parse_args(argv)

    try:
        evidence = verify_publication_contract(args.root, args.contract)
    except StablePublicationContractError as exc:
        print(json.dumps(_error_evidence(exc), sort_keys=True))
        return 2
    print(json.dumps(evidence, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
