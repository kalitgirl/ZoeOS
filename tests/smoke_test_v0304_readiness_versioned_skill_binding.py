import json
import tempfile
from pathlib import Path

from zoeos_integration.self_build_readiness import build_self_build_readiness

BASELINE = "ddbd66ae2c64ace0d595a92ceb69141f250b25e2"


def make_fixture(*, system_version="1.3", active_version="1.3") -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "modules/ZoeVoiceGen/releases" / f"v{active_version}").mkdir(parents=True)
    (root / "modules/ZoeVoiceGen/releases" / f"v{active_version}" / "package.part00").write_text(
        "part", encoding="utf-8"
    )
    (root / "tests").mkdir()
    (root / "tests/minimum_contract.py").write_text(
        'project_version = "1.3"\nassert project_version >= "1.2"\n',
        encoding="utf-8",
    )
    (root / "SELF_INSPECTION_MANIFEST.json").write_text(
        json.dumps({
            "inspect_before_change": [
                "VERSIONED_SKILL_COMPATIBILITY_MANIFEST.json",
                "VERSION_PIN_DRIFT_MANIFEST.json",
            ],
            "required_validation": ["smoke"],
        }),
        encoding="utf-8",
    )
    (root / "VERSIONED_SKILL_COMPATIBILITY_MANIFEST.json").write_text("{}\n", encoding="utf-8")
    (root / "VERSION_PIN_DRIFT_MANIFEST.json").write_text("{}\n", encoding="utf-8")
    (root / "ZOEOS_SYSTEM_MANIFEST.json").write_text(
        json.dumps({"zoevoicegen": {"project_version": system_version}}), encoding="utf-8"
    )
    (root / "modules/ZoeVoiceGen/CURRENT.json").write_text(
        json.dumps({
            "schema_version": 1,
            "module": "ZoeVoiceGen",
            "version": active_version,
            "release_path": f"releases/v{active_version}",
            "archive_sha256": "a" * 64,
            "archive_parts_glob": "package.part*",
            "entrypoint": f"ZoeVoiceGen_v{active_version}/backend.py",
        }),
        encoding="utf-8",
    )
    return root


clean = make_fixture()
first = build_self_build_readiness(clean, system_version="0.30.4", baseline_commit_sha=BASELINE)
second = build_self_build_readiness(clean, system_version="0.30.4", baseline_commit_sha=BASELINE)
assert first == second
assert first["ready_for_self_change_preflight"] is True
assert first["blockers"] == []
evidence = first["versioned_skill_evidence"]
assert evidence["compatibility"]["active_version"] == "1.3"
assert evidence["compatibility"]["compatible"] is True
assert len(evidence["compatibility"]["fingerprint_sha256"]) == 64
assert evidence["version_pin_drift"]["clean_for_compatible_upgrade_planning"] is True
assert evidence["version_pin_drift"]["upgrade_blockers"] == []
assert len(evidence["version_pin_drift"]["fingerprint_sha256"]) == 64

stale = make_fixture()
(stale / "tests/stale_contract.py").write_text(
    'class Skill:\n    project_version = "1.3"\nskill = Skill()\nassert skill.project_version == "1.2"\n',
    encoding="utf-8",
)
stale_packet = build_self_build_readiness(stale, system_version="0.30.4", baseline_commit_sha=BASELINE)
assert stale_packet["ready_for_self_change_preflight"] is False
assert stale_packet["versioned_skill_evidence"]["version_pin_drift"]["stale_exact_pins"][0]["pinned_version"] == "1.2"
assert any(item.startswith("version_pin_drift:stale_exact_version_pin:") for item in stale_packet["blockers"])

invalid = make_fixture(system_version="1.2", active_version="1.3")
invalid_packet = build_self_build_readiness(invalid, system_version="0.30.4", baseline_commit_sha=BASELINE)
assert invalid_packet["ready_for_self_change_preflight"] is False
assert invalid_packet["versioned_skill_evidence"]["compatibility"] is None
assert invalid_packet["versioned_skill_evidence"]["version_pin_drift"] is None
assert invalid_packet["blockers"] == [
    "versioned_skill_compatibility:system_manifest_active_version_mismatch"
]

legacy = Path(tempfile.mkdtemp())
(legacy / "SELF_INSPECTION_MANIFEST.json").write_text(
    json.dumps({"inspect_before_change": ["CONTROL.json"]}), encoding="utf-8"
)
(legacy / "CONTROL.json").write_text("{}\n", encoding="utf-8")
legacy_packet = build_self_build_readiness(legacy, system_version="0.14.1", baseline_commit_sha=BASELINE)
assert legacy_packet["ready_for_self_change_preflight"] is True
assert legacy_packet["versioned_skill_evidence"] is None

assert first["authority"] == {
    "mode": "advisory_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}

print(json.dumps({
    "v0304_readiness_binds_versioned_skill_contract": "pass",
    "v0304_readiness_binds_version_pin_drift": "pass",
    "v0304_stale_pin_blocks_readiness": "pass",
    "v0304_invalid_versioned_contract_blocks_readiness": "pass",
    "v0304_legacy_readiness_without_version_controls_preserved": "pass",
    "v0304_readiness_binding_deterministic": "pass",
    "v0304_readiness_binding_has_no_execution_authority": "pass"
}, indent=2))
