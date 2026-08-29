from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
import hashlib
import json
import re

SCHEMA = "zoeos.versioned-skill-compatibility.v1"
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class VersionedSkillCompatibilityError(ValueError):
    pass


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def parse_version(value: str) -> tuple[int, int, int]:
    match = _VERSION_RE.fullmatch(str(value or "").strip())
    if not match:
        raise VersionedSkillCompatibilityError("version_must_be_numeric_major_minor_or_patch")
    return tuple(int(part or 0) for part in match.groups())


def validate_versioned_skill_contract(
    project_root: str | Path = ".",
    *,
    module_dir: str = "modules/ZoeVoiceGen",
    system_manifest_key: str = "zoevoicegen",
    expected_module: str = "ZoeVoiceGen",
    minimum_version: str = "1.2",
) -> dict[str, Any]:
    """Validate one versioned ZoeOS sub-skill without executing its code.

    Historical tests may assert a minimum compatible version. The active
    module pointer and the system manifest must still agree exactly on the
    current selected version. The returned record is deterministic evidence
    only and has no repository or execution authority.
    """
    root = Path(project_root)
    system_path = root / "ZOEOS_SYSTEM_MANIFEST.json"
    current_path = root / module_dir / "CURRENT.json"

    if not system_path.is_file():
        raise VersionedSkillCompatibilityError("system_manifest_missing")
    if not current_path.is_file():
        raise VersionedSkillCompatibilityError("active_module_pointer_missing")

    try:
        system = json.loads(system_path.read_text(encoding="utf-8"))
        current = json.loads(current_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VersionedSkillCompatibilityError("invalid_json_control_file") from exc

    system_entry = system.get(system_manifest_key)
    if not isinstance(system_entry, Mapping):
        raise VersionedSkillCompatibilityError("system_manifest_skill_entry_missing")

    if current.get("module") != expected_module:
        raise VersionedSkillCompatibilityError("unexpected_module_name")

    active_version = str(current.get("version") or "").strip()
    system_version = str(system_entry.get("project_version") or "").strip()
    active_tuple = parse_version(active_version)
    system_tuple = parse_version(system_version)
    minimum_tuple = parse_version(minimum_version)

    if active_tuple < minimum_tuple:
        raise VersionedSkillCompatibilityError("active_version_below_historical_compatibility_floor")
    if system_tuple != active_tuple or system_version != active_version:
        raise VersionedSkillCompatibilityError("system_manifest_active_version_mismatch")

    release_path = str(current.get("release_path") or "").strip()
    expected_release_path = f"releases/v{active_version}"
    if release_path != expected_release_path:
        raise VersionedSkillCompatibilityError("active_release_path_version_mismatch")

    release_dir = current_path.parent / release_path
    if not release_dir.is_dir():
        raise VersionedSkillCompatibilityError("active_release_directory_missing")

    archive_sha256 = str(current.get("archive_sha256") or "").strip().lower()
    if not _HEX64_RE.fullmatch(archive_sha256):
        raise VersionedSkillCompatibilityError("archive_sha256_missing_or_invalid")

    parts_glob = str(current.get("archive_parts_glob") or "").strip()
    if not parts_glob:
        raise VersionedSkillCompatibilityError("archive_parts_glob_missing")
    parts = sorted(path.name for path in release_dir.glob(parts_glob) if path.is_file())
    if not parts:
        raise VersionedSkillCompatibilityError("active_release_parts_missing")

    entrypoint = str(current.get("entrypoint") or "").strip()
    if not entrypoint:
        raise VersionedSkillCompatibilityError("entrypoint_missing")
    if f"v{active_version}" not in entrypoint:
        raise VersionedSkillCompatibilityError("entrypoint_version_mismatch")

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "module": expected_module,
        "module_dir": module_dir,
        "system_manifest_key": system_manifest_key,
        "minimum_compatible_version": minimum_version,
        "active_version": active_version,
        "system_manifest_version": system_version,
        "release_path": release_path,
        "archive_sha256": archive_sha256,
        "archive_part_count": len(parts),
        "compatible": True,
        "authority": {
            "mode": "advisory_validation_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result
