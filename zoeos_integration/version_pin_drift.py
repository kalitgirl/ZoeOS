from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from .versioned_skill_compatibility import (
    VersionedSkillCompatibilityError,
    parse_version,
    validate_versioned_skill_contract,
)

SCHEMA = "zoeos.version-pin-drift.v1"


class VersionPinDriftError(ValueError):
    pass


def _canonical(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


def _is_version_field(node: ast.AST, field_name: str) -> bool:
    if isinstance(node, ast.Attribute):
        return node.attr == field_name
    if isinstance(node, ast.Subscript):
        key = node.slice
        return isinstance(key, ast.Constant) and key.value == field_name
    return False


def _string_version(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return None
    value = node.value.strip()
    try:
        parse_version(value)
    except VersionedSkillCompatibilityError:
        return None
    return value


def _exact_version_pins(tree: ast.AST, field_name: str) -> list[dict[str, Any]]:
    pins: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        operands = [node.left, *node.comparators]
        for index, op in enumerate(node.ops):
            if not isinstance(op, ast.Eq):
                continue
            left = operands[index]
            right = operands[index + 1]
            if _is_version_field(left, field_name):
                version = _string_version(right)
            elif _is_version_field(right, field_name):
                version = _string_version(left)
            else:
                version = None
            if version is not None:
                pins.append({"line": int(getattr(node, "lineno", 0) or 0), "pinned_version": version})
    return pins


def scan_version_pin_drift(
    project_root: str | Path = ".",
    *,
    module_dir: str = "modules/ZoeVoiceGen",
    system_manifest_key: str = "zoevoicegen",
    expected_module: str = "ZoeVoiceGen",
    minimum_version: str = "1.2",
    search_roots: Sequence[str] = ("tests",),
    field_name: str = "project_version",
) -> dict[str, Any]:
    """Find historical exact version pins that can block a compatible upgrade.

    The scanner parses Python test source without importing or executing it.
    Exact equality pins below the active version are reported as stale upgrade
    blockers. Minimum-version assertions such as >= are intentionally ignored.
    The result is deterministic advisory evidence and cannot edit tests.
    """
    root = Path(project_root)
    contract = validate_versioned_skill_contract(
        root,
        module_dir=module_dir,
        system_manifest_key=system_manifest_key,
        expected_module=expected_module,
        minimum_version=minimum_version,
    )
    active_version = contract["active_version"]
    active_tuple = parse_version(active_version)

    stale: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    future: list[dict[str, Any]] = []
    parse_errors: list[dict[str, Any]] = []
    scanned: list[str] = []

    for search_root in sorted(set(str(item) for item in search_roots)):
        base = root / search_root
        if not base.exists():
            continue
        for path in sorted(p for p in base.rglob("*.py") if p.is_file()):
            relative = path.relative_to(root).as_posix()
            scanned.append(relative)
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
            except (OSError, UnicodeError, SyntaxError) as exc:
                parse_errors.append({
                    "path": relative,
                    "reason": type(exc).__name__,
                })
                continue

            for pin in _exact_version_pins(tree, field_name):
                pinned_tuple = parse_version(pin["pinned_version"])
                finding = {
                    "path": relative,
                    "line": pin["line"],
                    "field": field_name,
                    "pinned_version": pin["pinned_version"],
                    "active_version": active_version,
                }
                if pinned_tuple < active_tuple:
                    stale.append(finding)
                elif pinned_tuple == active_tuple:
                    current.append(finding)
                else:
                    future.append(finding)

    stale.sort(key=lambda item: (item["path"], item["line"], item["pinned_version"]))
    current.sort(key=lambda item: (item["path"], item["line"], item["pinned_version"]))
    future.sort(key=lambda item: (item["path"], item["line"], item["pinned_version"]))
    parse_errors.sort(key=lambda item: (item["path"], item["reason"]))

    blockers = [f"stale_exact_version_pin:{item['path']}:{item['line']}:{item['pinned_version']}" for item in stale]
    blockers.extend(f"unparseable_test:{item['path']}:{item['reason']}" for item in parse_errors)

    result: dict[str, Any] = {
        "schema": SCHEMA,
        "module": expected_module,
        "active_version": active_version,
        "minimum_compatible_version": minimum_version,
        "field_name": field_name,
        "search_roots": sorted(set(str(item) for item in search_roots)),
        "scanned_files": scanned,
        "stale_exact_pins": stale,
        "current_exact_pins": current,
        "future_exact_pins": future,
        "parse_errors": parse_errors,
        "upgrade_blockers": sorted(blockers),
        "clean_for_compatible_upgrade_planning": not blockers,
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
