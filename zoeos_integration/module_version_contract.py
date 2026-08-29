from __future__ import annotations

from typing import Any, Mapping
import hashlib
import json
import re

SCHEMA = "zoeos.module-version-contract.v1"
_VERSION_RE = re.compile(r"^\d+(?:\.\d+){1,2}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class ModuleVersionContractError(ValueError):
    pass


def _version_tuple(value: str) -> tuple[int, ...]:
    text = str(value or "").strip()
    if not _VERSION_RE.fullmatch(text):
        raise ModuleVersionContractError("version_must_be_numeric_semver")
    return tuple(int(part) for part in text.split("."))


def _fingerprint(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_module_version_contract(
    system_manifest: Mapping[str, Any],
    active_pointer: Mapping[str, Any],
    *,
    system_key: str,
    module_name: str,
    minimum_compatible_version: str,
) -> dict[str, Any]:
    """Validate an independently versioned ZoeOS module without freezing old versions.

    The active module pointer is the exact-version source of truth. Historical
    compatibility checks declare only the oldest version they still support.
    The result is deterministic evidence and grants no execution authority.
    """
    minimum_tuple = _version_tuple(minimum_compatible_version)
    module_state = system_manifest.get(system_key)
    if not isinstance(module_state, Mapping):
        raise ModuleVersionContractError("system_module_state_missing")

    system_version = str(module_state.get("project_version") or "").strip()
    active_version = str(active_pointer.get("version") or "").strip()
    system_tuple = _version_tuple(system_version)
    active_tuple = _version_tuple(active_version)

    blockers: list[str] = []
    if active_pointer.get("module") != module_name:
        blockers.append("active_pointer_module_mismatch")
    if system_version != active_version:
        blockers.append("system_and_active_pointer_version_mismatch")
    if active_tuple < minimum_tuple or system_tuple < minimum_tuple:
        blockers.append("active_version_below_minimum_compatible_version")

    release_path = str(active_pointer.get("release_path") or "")
    if release_path != f"releases/v{active_version}":
        blockers.append("active_pointer_release_path_mismatch")

    archive_sha = str(active_pointer.get("archive_sha256") or "").lower()
    if not _HEX64_RE.fullmatch(archive_sha):
        blockers.append("active_pointer_archive_sha256_invalid")

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "module": module_name,
        "system_key": system_key,
        "system_version": system_version,
        "active_pointer_version": active_version,
        "minimum_compatible_version": minimum_compatible_version,
        "compatible": not blockers,
        "blockers": sorted(dict.fromkeys(blockers)),
        "authority": {
            "mode": "advisory_validation_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False
        }
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result
