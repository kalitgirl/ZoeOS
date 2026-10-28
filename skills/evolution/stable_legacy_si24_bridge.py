"""Strict, host-pinned, read-only verification of the si23 -> si24 -> si25 chain.

The si24 archive inherited an si23 release record and used a noncanonical
release directory. Rather than weakening the frozen si14 inspector or changing
issued artifacts, this adapter validates the *original* archives and constructs
an exact, in-memory logical view of the historical si24 parent. No ZIP member
is extracted or imported. The adapter does not confer release authority.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat
import tempfile
from typing import Any

from .stable_candidate_bundle_inspector import (
    StableCandidatePreflightError, _inspect_contents, _parse_sums, _read_members,
    inspect_candidate_bundle,
)
from .stable_candidate_pinned_preflight import _private_copy, _snapshot_bytes

SCHEMA = "zoeos.legacy-si24-parent-bridge.v1"
VERSION = "0.1.0"
_S23 = "0.94.0-p17-si23"
_S24 = "0.94.0-p17-si24"
_S25 = "0.94.0-p17-si25"
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_P23 = f"candidate_releases/v{_S23}/"
_P24_RAW = f"candidate_releases/{_S24}/"
_P24_CANON = f"candidate_releases/v{_S24}/"
_R23 = f"ZoeOS_v{_S23}_build_step.json"
_R24_RAW = f"ZoeOS_{_S24}_build_step.json"
_R24_CANON = f"ZoeOS_v{_S24}_build_step.json"
_R25 = f"candidate_releases/v{_S25}/ZoeOS_v{_S25}_build_step.json"
_R23_NAMES = frozenset({_P23 + n for n in ("SHA256SUMS.txt", "CHANGELOG.txt", _R23)})
_R24_NAMES = frozenset({_P24_RAW + n for n in ("SHA256SUMS.txt", "CHANGELOG.txt", _R24_RAW)})
_CHANGED_23_TO_24 = frozenset({
    "source_overlay/skills/evolution/STABLE_INTEGRATION_WORK_ORDER.md",
    "source_overlay/skills/evolution/stable_integration_work_order.py",
    "source_overlay/skills/evolution/stable_integration_work_order_manifest.json",
})
_ADDED_23_TO_24 = frozenset({"source_overlay/tests/test_evolution_stable_integration_work_order_history_si24.py"})


class StableLegacySi24BridgeError(ValueError):
    """Do not rely on this chain; fail closed for owner review."""


def _fail(reason: str) -> None:
    raise StableLegacySi24BridgeError("legacy_si24_bridge_" + reason)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _manifest(digests: dict[str, str]) -> bytes:
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(digests.items())).encode("utf-8")


def _check_raw_archive(parts: dict[str, bytes], release_prefix: str,
                       record_name: str, expected_release_names: frozenset[str]) -> None:
    """Validate all unmodified original byte hashes and exact release layout."""
    if {name for name in parts if name.startswith("candidate_releases/")} != expected_release_names:
        _fail("unexpected_historical_release_members")
    for name in ("BUNDLE_SHA256SUMS.txt", "SOURCE_SHA256SUMS.txt",
                 release_prefix + "SHA256SUMS.txt", release_prefix + "CHANGELOG.txt",
                 release_prefix + record_name):
        if name not in parts:
            _fail("required_member_missing")
    bundle = _parse_sums(parts["BUNDLE_SHA256SUMS.txt"])
    if set(bundle) != set(parts) - {"BUNDLE_SHA256SUMS.txt"}:
        _fail("raw_bundle_coverage_invalid")
    if any(_sha(parts[name]) != digest for name, digest in bundle.items()):
        _fail("raw_bundle_checksum_mismatch")
    sources = {name for name in parts if name.startswith("source_overlay/")}
    source_sums = _parse_sums(parts["SOURCE_SHA256SUMS.txt"])
    if not sources or set(source_sums) != sources:
        _fail("raw_source_coverage_invalid")
    if any(_sha(parts[name]) != digest for name, digest in source_sums.items()):
        _fail("raw_source_checksum_mismatch")
    release_sums = _parse_sums(parts[release_prefix + "SHA256SUMS.txt"])
    if set(release_sums) != {"CHANGELOG.txt", record_name}:
        _fail("unexpected_release_local_manifest_paths")
    if (release_sums["CHANGELOG.txt"] != _sha(parts[release_prefix + "CHANGELOG.txt"])
            or release_sums[record_name] != _sha(parts[release_prefix + record_name])):
        _fail("raw_release_checksum_mismatch")


def _canonical_si23(parts: dict[str, bytes]) -> dict[str, bytes]:
    canon = dict(parts)
    release = _P23 + "SHA256SUMS.txt"
    canon[release] = _manifest({
        _P23 + "CHANGELOG.txt": _sha(parts[_P23 + "CHANGELOG.txt"]),
        _P23 + _R23: _sha(parts[_P23 + _R23]),
    })
    canon["BUNDLE_SHA256SUMS.txt"] = _manifest({
        name: _sha(value) for name, value in canon.items()
        if name != "BUNDLE_SHA256SUMS.txt"
    })
    return canon


def _canonical_si24(parts: dict[str, bytes]) -> dict[str, bytes]:
    # Remove ONLY the three already-authenticated inherited si23 metadata
    # entries. Rename ONLY the exact si24 entries, never arbitrary ZIP names.
    canon = {name: value for name, value in parts.items()
             if name not in _R23_NAMES and name not in _R24_NAMES}
    canon[_P24_CANON + "CHANGELOG.txt"] = parts[_P24_RAW + "CHANGELOG.txt"]
    canon[_P24_CANON + _R24_CANON] = parts[_P24_RAW + _R24_RAW]
    canon[_P24_CANON + "SHA256SUMS.txt"] = _manifest({
        _P24_CANON + "CHANGELOG.txt": _sha(canon[_P24_CANON + "CHANGELOG.txt"]),
        _P24_CANON + _R24_CANON: _sha(canon[_P24_CANON + _R24_CANON]),
    })
    canon["BUNDLE_SHA256SUMS.txt"] = _manifest({
        name: _sha(value) for name, value in canon.items()
        if name != "BUNDLE_SHA256SUMS.txt"
    })
    return canon


def _record(parts: dict[str, bytes], path: str) -> dict[str, Any]:
    """Reject duplicate JSON keys instead of accepting shadowed fields."""
    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                _fail("duplicate_build_record_json_key")
            obj[key] = value
        return obj

    try:
        parsed = json.loads(parts[path].decode("utf-8"), object_pairs_hook=no_duplicates,
                            parse_constant=lambda _: _fail("nonfinite_build_record_json"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise StableLegacySi24BridgeError("legacy_si24_bridge_invalid_build_record_json") from exc
    if type(parsed) is not dict:
        _fail("invalid_build_record_shape")
    return parsed


def inspect_pinned_legacy_si24_bridge(
    child_si25_path: Path,
    *,
    expected_child_si25_sha256: str,
    legacy_si24_path: Path,
    expected_legacy_si24_sha256: str,
    expected_si24_record_sha256: str,
    historical_si23_path: Path,
    expected_historical_si23_sha256: str,
    expected_si23_record_sha256: str,
) -> dict[str, Any]:
    """Verify known si23->si24->si25 lineage from independent host-owned pins.

    Caller must authenticate pins out of band. A correct report is an owner
    review aid, never permission to execute tests, edit, merge, or deploy.
    """
    for name, value in (("si24_record", expected_si24_record_sha256),
                        ("si23_record", expected_si23_record_sha256)):
        if type(value) is not str or not _SHA.fullmatch(value):
            _fail(name + "_pin_invalid")
    raw25 = _snapshot_bytes(child_si25_path, expected_child_si25_sha256)
    raw24 = _snapshot_bytes(legacy_si24_path, expected_legacy_si24_sha256)
    raw23 = _snapshot_bytes(historical_si23_path, expected_historical_si23_sha256)
    with tempfile.TemporaryDirectory(prefix="zoeos-si24-bridge-") as temp:
        stage = Path(temp)
        if stat.S_IMODE(stage.stat().st_mode) != 0o700:
            _fail("private_staging_mode_invalid")
        z25 = _private_copy(stage, "si25.zip", raw25)
        z24 = _private_copy(stage, "si24.zip", raw24)
        z23 = _private_copy(stage, "si23.zip", raw23)
        child_report = inspect_candidate_bundle(z25)
        child, hash25 = _read_members(z25)
        parent, hash24 = _read_members(z24)
        historical, hash23 = _read_members(z23)
        if (hash25 != expected_child_si25_sha256 or hash24 != expected_legacy_si24_sha256
                or hash23 != expected_historical_si23_sha256):
            _fail("staged_archive_digest_mismatch")
        _check_raw_archive(historical, _P23, _R23, _R23_NAMES)
        _check_raw_archive(parent, _P24_RAW, _R24_RAW, _R23_NAMES | _R24_NAMES)
        # Only the TWO known inherited incompatibilities are eligible.
        for original, digest, expected in (
            (historical, hash23, "candidate_preflight_release_manifest_incomplete"),
            (parent, hash24, "candidate_preflight_build_record_ambiguous"),
        ):
            try:
                _inspect_contents(original, digest)
            except StableCandidatePreflightError as exc:
                if str(exc) != expected:
                    _fail("unexpected_strict_inspector_failure")
            else:
                _fail("legacy_exception_not_required")
        prior_report = _inspect_contents(_canonical_si23(historical), hash23)
        parent_report = _inspect_contents(_canonical_si24(parent), hash24)

    if (prior_report["candidate_version"] != _S23 or parent_report["candidate_version"] != _S24
            or child_report["candidate_version"] != _S25):
        _fail("incorrect_version_chain")
    if (prior_report["build_record_sha256"] != expected_si23_record_sha256
            or parent_report["build_record_sha256"] != expected_si24_record_sha256):
        _fail("historical_build_record_pin_mismatch")
    # Parent may carry exactly the original si23 metadata. No invented history.
    if any(parent[name] != historical[name] for name in _R23_NAMES):
        _fail("inherited_si23_release_metadata_mismatch")
    sources23 = {n: value for n, value in historical.items() if n.startswith("source_overlay/")}
    sources24 = {n: value for n, value in parent.items() if n.startswith("source_overlay/")}
    sources25 = {n: value for n, value in child.items() if n.startswith("source_overlay/")}
    if (set(sources23) - set(sources24)
            or {n for n in sources23 if n in sources24 and sources23[n] != sources24[n]} != _CHANGED_23_TO_24
            or set(sources24) - set(sources23) != _ADDED_23_TO_24):
        _fail("si23_to_si24_source_change_scope_unexpected")
    if any(sources25.get(n) != value for n, value in sources24.items()):
        _fail("si24_source_regressed_in_si25")
    older = _record(historical, _P23 + _R23)
    middle = _record(parent, _P24_RAW + _R24_RAW)
    child_record = _record(child, _R25)
    if (older.get("version") != _S23 or middle.get("version") != _S24
            or child_record.get("version") != _S25):
        _fail("record_version_mismatch")
    bind24 = middle.get("verified_parent_step")
    if type(bind24) is not dict or (bind24.get("version") != _S23
            or bind24.get("bundle_sha256") != hash23
            or type(bind24.get("source_overlay_files_byte_identical")) is not int
            or bind24["source_overlay_files_byte_identical"] != len(sources23) - len(_CHANGED_23_TO_24)):
        _fail("si24_parent_binding_invalid")
    bind25 = child_record.get("verified_parent_step")
    if type(bind25) is not dict or (bind25.get("version") != _S24
            or bind25.get("bundle_sha256") != hash24
            or bind25.get("artifact_sha256") != parent_report["build_record_sha256"]
            or type(bind25.get("source_overlay_files_byte_identical")) is not int
            or bind25["source_overlay_files_byte_identical"] != len(sources24)):
        _fail("si25_parent_binding_invalid")
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "component_version": VERSION,
        "state": "historical_chain_verified_owner_review_required",
        "versions": [_S23, _S24, _S25],
        "archive_sha256": {"si23": hash23, "si24": hash24, "si25": hash25},
        "record_sha256": {"si23": prior_report["build_record_sha256"],
                          "si24": parent_report["build_record_sha256"],
                          "si25": child_report["build_record_sha256"]},
        "source_file_counts": {"si23": len(sources23), "si24": len(sources24),
                               "si25": len(sources25)},
        "checks": [
            "independent_host_pins_and_private_one_read_snapshots",
            "all_original_archives_and_release_manifest_bytes_verified",
            "si23_inherited_release_metadata_byte_identical",
            "only_documented_si24_repackaging_normalized_in_memory",
            "frozen_si14_semantics_passed_on_known_historical_logical_views",
            "strict_unmodified_si25_inspector_passed",
            "exact_si23_to_si24_change_scope_and_si24_to_si25_preservation",
            "both_historical_parent_bindings_verified",
        ],
        "authority": child_report["authority"],
        "learning_hook": {"classification": "historical_si24_packaging_compatibility_verified",
                          "allowed_action": "owner_review_only", "memory_written": False},
        "next_safe_step": "Review isolated ZoeOS app integration, full tests, Xcode, and CI before promotion.",
        "warning": "In-memory logical views are not rewritten releases. SHA-256 pins require independent host authentication; no app integration, build, CI or release authority is implied.",
    }
    report["report_fingerprint_sha256"] = _sha(json.dumps(report, sort_keys=True,
        separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return report
