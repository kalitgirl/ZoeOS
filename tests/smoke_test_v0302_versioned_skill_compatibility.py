import json
import tempfile
from pathlib import Path

from zoeos_integration.versioned_skill_compatibility import (
    VersionedSkillCompatibilityError,
    validate_versioned_skill_contract,
)

ROOT = Path(__file__).resolve().parents[1]

actual_a = validate_versioned_skill_contract(ROOT)
actual_b = validate_versioned_skill_contract(ROOT)
assert actual_a == actual_b
assert actual_a["active_version"] == "1.3"
assert actual_a["system_manifest_version"] == "1.3"
assert actual_a["minimum_compatible_version"] == "1.2"
assert actual_a["compatible"] is True
assert actual_a["archive_part_count"] > 0
assert len(actual_a["fingerprint_sha256"]) == 64


def make_fixture() -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "modules/ZoeVoiceGen/releases/v1.3").mkdir(parents=True)
    (root / "modules/ZoeVoiceGen/releases/v1.3/package.part00").write_text("part", encoding="utf-8")
    (root / "ZOEOS_SYSTEM_MANIFEST.json").write_text(
        json.dumps({"zoevoicegen": {"project_version": "1.3"}}), encoding="utf-8"
    )
    (root / "modules/ZoeVoiceGen/CURRENT.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "module": "ZoeVoiceGen",
                "version": "1.3",
                "release_path": "releases/v1.3",
                "archive_sha256": "a" * 64,
                "archive_parts_glob": "package.part*",
                "entrypoint": "ZoeVoiceGen_v1.3/backend.py",
            }
        ),
        encoding="utf-8",
    )
    return root


fixture = make_fixture()
assert validate_versioned_skill_contract(fixture)["compatible"] is True

system_mismatch = make_fixture()
(system_mismatch / "ZOEOS_SYSTEM_MANIFEST.json").write_text(
    json.dumps({"zoevoicegen": {"project_version": "1.2"}}), encoding="utf-8"
)
try:
    validate_versioned_skill_contract(system_mismatch)
    raise AssertionError("system/current version mismatch must fail")
except VersionedSkillCompatibilityError as exc:
    assert str(exc) == "system_manifest_active_version_mismatch"

below_floor = make_fixture()
(below_floor / "modules/ZoeVoiceGen/releases/v1.1").mkdir(parents=True)
(below_floor / "modules/ZoeVoiceGen/releases/v1.1/package.part00").write_text("part", encoding="utf-8")
(below_floor / "ZOEOS_SYSTEM_MANIFEST.json").write_text(
    json.dumps({"zoevoicegen": {"project_version": "1.1"}}), encoding="utf-8"
)
(below_floor / "modules/ZoeVoiceGen/CURRENT.json").write_text(
    json.dumps(
        {
            "schema_version": 1,
            "module": "ZoeVoiceGen",
            "version": "1.1",
            "release_path": "releases/v1.1",
            "archive_sha256": "b" * 64,
            "archive_parts_glob": "package.part*",
            "entrypoint": "ZoeVoiceGen_v1.1/backend.py",
        }
    ),
    encoding="utf-8",
)
try:
    validate_versioned_skill_contract(below_floor)
    raise AssertionError("below-floor module must fail")
except VersionedSkillCompatibilityError as exc:
    assert str(exc) == "active_version_below_historical_compatibility_floor"

bad_hash = make_fixture()
current_path = bad_hash / "modules/ZoeVoiceGen/CURRENT.json"
current = json.loads(current_path.read_text(encoding="utf-8"))
current["archive_sha256"] = "not-a-sha"
current_path.write_text(json.dumps(current), encoding="utf-8")
try:
    validate_versioned_skill_contract(bad_hash)
    raise AssertionError("invalid archive digest must fail")
except VersionedSkillCompatibilityError as exc:
    assert str(exc) == "archive_sha256_missing_or_invalid"

missing_release = make_fixture()
current_path = missing_release / "modules/ZoeVoiceGen/CURRENT.json"
current = json.loads(current_path.read_text(encoding="utf-8"))
current["release_path"] = "releases/v9.9"
current_path.write_text(json.dumps(current), encoding="utf-8")
try:
    validate_versioned_skill_contract(missing_release)
    raise AssertionError("version-inconsistent release path must fail")
except VersionedSkillCompatibilityError as exc:
    assert str(exc) == "active_release_path_version_mismatch"

assert actual_a["authority"]["mode"] == "advisory_validation_only"
assert actual_a["authority"]["may_execute_commands"] is False
assert actual_a["authority"]["may_edit_files"] is False
assert actual_a["authority"]["may_stage_or_push"] is False
assert actual_a["authority"]["may_merge"] is False
assert actual_a["authority"]["may_promote"] is False

print(json.dumps({
    "v0302_historical_voice_contract_accepts_newer_compatible_release": "pass",
    "v0302_active_pointer_matches_system_manifest_exactly": "pass",
    "v0302_below_compatibility_floor_rejected": "pass",
    "v0302_invalid_archive_evidence_rejected": "pass",
    "v0302_release_path_drift_rejected": "pass",
    "v0302_validator_deterministic": "pass",
    "v0302_validator_has_no_execution_authority": "pass"
}, indent=2))
