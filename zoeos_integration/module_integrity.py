from __future__ import annotations

from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any, Mapping
import base64
import binascii
import hashlib
import json
import re
import zipfile

SCHEMA = "zoeos.module-integrity.v1"
_VERSION_RE = re.compile(r"^\d+(?:\.\d+){1,2}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class ModuleIntegrityError(ValueError):
    pass


def _fingerprint(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _version_tuple(value: str) -> tuple[int, ...]:
    text = str(value or "").strip()
    if not _VERSION_RE.fullmatch(text):
        raise ModuleIntegrityError("version_must_be_numeric_semver")
    parts = tuple(int(part) for part in text.split("."))
    return parts + (0,) * (3 - len(parts))


def decode_base64_parts(parts: list[Path]) -> bytes:
    """Decode text-safe package parts, restoring only omitted final padding."""
    if not parts:
        raise ModuleIntegrityError("active_release_parts_missing")
    try:
        encoded = "".join(part.read_text(encoding="ascii").strip() for part in parts)
    except (OSError, UnicodeError) as exc:
        raise ModuleIntegrityError("active_release_parts_unreadable") from exc
    remainder = len(encoded) % 4
    if remainder == 1:
        raise ModuleIntegrityError("active_release_base64_length_invalid")
    if remainder:
        encoded += "=" * (4 - remainder)
    try:
        return base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ModuleIntegrityError("active_release_base64_invalid") from exc


def validate_module_version_contract(
    system_manifest: Mapping[str, Any],
    active_pointer: Mapping[str, Any],
    *,
    system_key: str,
    module_name: str,
    minimum_compatible_version: str,
) -> dict[str, Any]:
    minimum = _version_tuple(minimum_compatible_version)
    module_state = system_manifest.get(system_key)
    if not isinstance(module_state, Mapping):
        raise ModuleIntegrityError("system_module_state_missing")

    system_version = str(module_state.get("project_version") or "").strip()
    active_version = str(active_pointer.get("version") or "").strip()
    system_tuple = _version_tuple(system_version)
    active_tuple = _version_tuple(active_version)

    blockers: list[str] = []
    if active_pointer.get("module") != module_name:
        blockers.append("active_pointer_module_mismatch")
    if system_version != active_version:
        blockers.append("system_and_active_pointer_version_mismatch")
    if system_tuple < minimum or active_tuple < minimum:
        blockers.append("active_version_below_minimum_compatible_version")
    if str(active_pointer.get("release_path") or "") != f"releases/v{active_version}":
        blockers.append("active_pointer_release_path_mismatch")
    archive_sha = str(active_pointer.get("archive_sha256") or "").lower()
    if not _HEX64_RE.fullmatch(archive_sha):
        blockers.append("active_pointer_archive_sha256_invalid")

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "kind": "version_contract",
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
            "may_promote": False,
        },
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result


def _safe_member_name(name: str) -> bool:
    pure = PurePosixPath(name.replace("\\", "/"))
    return bool(name) and not pure.is_absolute() and ".." not in pure.parts


def inspect_active_module_release(
    module_root: str | Path,
    active_pointer: Mapping[str, Any],
) -> dict[str, Any]:
    """Inspect active package bytes without executing or extracting them."""
    root = Path(module_root).resolve()
    version = str(active_pointer.get("version") or "").strip()
    release_path = str(active_pointer.get("release_path") or "")
    expected_sha = str(active_pointer.get("archive_sha256") or "").lower()
    glob_pattern = str(active_pointer.get("archive_parts_glob") or "package.part*")
    entrypoint = str(active_pointer.get("entrypoint") or "")

    blockers: list[str] = []
    observed_sha: str | None = None
    part_count = 0
    zip_member_count: int | None = None

    release_dir = (root / release_path).resolve()
    if release_dir != root and root not in release_dir.parents:
        blockers.append("active_release_path_escape")
    elif not release_dir.is_dir():
        blockers.append("active_release_directory_missing")
    else:
        parts = sorted(release_dir.glob(glob_pattern))
        part_count = len(parts)
        try:
            archive = decode_base64_parts(parts)
        except ModuleIntegrityError as exc:
            blockers.append(str(exc))
        else:
            observed_sha = hashlib.sha256(archive).hexdigest()
            if not _HEX64_RE.fullmatch(expected_sha):
                blockers.append("active_pointer_archive_sha256_invalid")
            elif observed_sha != expected_sha:
                blockers.append("active_archive_checksum_mismatch")
            else:
                try:
                    with zipfile.ZipFile(BytesIO(archive)) as zf:
                        bad_member = zf.testzip()
                        names = zf.namelist()
                        zip_member_count = len(names)
                        if bad_member is not None:
                            blockers.append("active_archive_crc_failure")
                        if any(not _safe_member_name(name) for name in names):
                            blockers.append("active_archive_path_escape")
                        if entrypoint not in names:
                            blockers.append("active_archive_entrypoint_missing")
                except zipfile.BadZipFile:
                    blockers.append("active_archive_invalid_zip")

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "kind": "release_integrity",
        "module": str(active_pointer.get("module") or ""),
        "version": version,
        "release_path": release_path,
        "expected_archive_sha256": expected_sha,
        "observed_archive_sha256": observed_sha,
        "part_count": part_count,
        "zip_member_count": zip_member_count,
        "runtime_ready": not blockers,
        "blockers": sorted(dict.fromkeys(blockers)),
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


def load_verified_module_archive(module_root: str | Path, active_pointer: Mapping[str, Any]) -> bytes:
    """Return package bytes only when the complete active-release integrity gate passes."""
    report = inspect_active_module_release(module_root, active_pointer)
    if not report["runtime_ready"]:
        raise ModuleIntegrityError(report["blockers"][0])
    root = Path(module_root).resolve()
    release_dir = (root / str(active_pointer["release_path"])).resolve()
    parts = sorted(release_dir.glob(str(active_pointer.get("archive_parts_glob") or "package.part*")))
    return decode_base64_parts(parts)
