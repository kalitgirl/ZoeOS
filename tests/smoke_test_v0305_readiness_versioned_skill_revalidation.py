import hashlib
import json
import tempfile
from pathlib import Path

from zoeos_integration.self_build_readiness import build_self_build_readiness
from zoeos_integration.self_build_readiness_verifier import verify_self_build_readiness

BASELINE = "70086dcf1fe5fe8a964988139cd9e68a7664a2e3"


def make_fixture() -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "modules/ZoeVoiceGen/releases/v1.3").mkdir(parents=True)
    (root / "modules/ZoeVoiceGen/releases/v1.3/package.part00").write_text("part", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests/minimum_contract.py").write_text(
        'class Skill:\n    project_version = "1.3"\nskill = Skill()\nassert skill.project_version >= "1.2"\n',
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
        json.dumps({"zoevoicegen": {"project_version": "1.3"}}), encoding="utf-8"
    )
    (root / "modules/ZoeVoiceGen/CURRENT.json").write_text(
        json.dumps({
            "schema_version": 1,
            "module": "ZoeVoiceGen",
            "version": "1.3",
            "release_path": "releases/v1.3",
            "archive_sha256": "a" * 64,
            "archive_parts_glob": "package.part*",
            "entrypoint": "ZoeVoiceGen_v1.3/backend.py",
        }),
        encoding="utf-8",
    )
    return root


def refingerprint(packet: dict) -> dict:
    updated = json.loads(json.dumps(packet))
    updated.pop("fingerprint_sha256", None)
    canonical = json.dumps(updated, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    updated["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return updated


clean = make_fixture()
packet = build_self_build_readiness(clean, system_version="0.30.5", baseline_commit_sha=BASELINE)
first = verify_self_build_readiness(clean, packet, expected_baseline_commit_sha=BASELINE)
second = verify_self_build_readiness(clean, packet, expected_baseline_commit_sha=BASELINE)
assert first == second
assert first["ready_for_self_change_preflight_handoff"] is True
assert first["versioned_skill_evidence_current"] is True
assert first["blockers"] == []
assert first["current_versioned_skill_compatibility_fingerprint_sha256"] == packet["versioned_skill_evidence"]["compatibility"]["fingerprint_sha256"]
assert first["current_version_pin_drift_fingerprint_sha256"] == packet["versioned_skill_evidence"]["version_pin_drift"]["fingerprint_sha256"]

module_drift = make_fixture()
module_packet = build_self_build_readiness(module_drift, system_version="0.30.5", baseline_commit_sha=BASELINE)
current_path = module_drift / "modules/ZoeVoiceGen/CURRENT.json"
current = json.loads(current_path.read_text(encoding="utf-8"))
current["archive_sha256"] = "b" * 64
current_path.write_text(json.dumps(current), encoding="utf-8")
module_result = verify_self_build_readiness(module_drift, module_packet, expected_baseline_commit_sha=BASELINE)
assert module_result["ready_for_self_change_preflight_handoff"] is False
assert module_result["versioned_skill_evidence_current"] is False
assert "versioned_skill_evidence_drift" in module_result["blockers"]

new_stale = make_fixture()
stale_packet = build_self_build_readiness(new_stale, system_version="0.30.5", baseline_commit_sha=BASELINE)
(new_stale / "tests/post_readiness_stale_pin.py").write_text(
    'class Skill:\n    project_version = "1.3"\nskill = Skill()\nassert skill.project_version == "1.2"\n',
    encoding="utf-8",
)
stale_result = verify_self_build_readiness(new_stale, stale_packet, expected_baseline_commit_sha=BASELINE)
assert stale_result["ready_for_self_change_preflight_handoff"] is False
assert stale_result["versioned_skill_evidence_current"] is False
assert any(item.startswith("version_pin_drift:stale_exact_version_pin:") for item in stale_result["blockers"])
assert "versioned_skill_evidence_drift" in stale_result["blockers"]

tamper_root = make_fixture()
tampered = build_self_build_readiness(tamper_root, system_version="0.30.5", baseline_commit_sha=BASELINE)
tampered = json.loads(json.dumps(tampered))
tampered["versioned_skill_evidence"]["compatibility"]["archive_sha256"] = "c" * 64
tampered = refingerprint(tampered)
tampered_result = verify_self_build_readiness(tamper_root, tampered, expected_baseline_commit_sha=BASELINE)
assert tampered_result["packet_integrity_ok"] is True
assert tampered_result["ready_for_self_change_preflight_handoff"] is False
assert tampered_result["versioned_skill_evidence_current"] is False
assert "versioned_skill_evidence_drift" in tampered_result["blockers"]

legacy = Path(tempfile.mkdtemp())
(legacy / "SELF_INSPECTION_MANIFEST.json").write_text(
    json.dumps({"inspect_before_change": ["CONTROL.json"], "required_validation": ["smoke"]}),
    encoding="utf-8",
)
(legacy / "CONTROL.json").write_text("{}\n", encoding="utf-8")
legacy_packet = build_self_build_readiness(legacy, system_version="0.30.5", baseline_commit_sha=BASELINE)
assert legacy_packet["versioned_skill_evidence"] is None
legacy_result = verify_self_build_readiness(legacy, legacy_packet, expected_baseline_commit_sha=BASELINE)
assert legacy_result["ready_for_self_change_preflight_handoff"] is True
assert legacy_result["versioned_skill_evidence_current"] is True
assert legacy_result["current_versioned_skill_compatibility_fingerprint_sha256"] is None
assert legacy_result["current_version_pin_drift_fingerprint_sha256"] is None

assert first["authority"] == {
    "mode": "advisory_only",
    "may_execute_commands": False,
    "may_edit_files": False,
    "may_stage_or_push": False,
    "may_merge": False,
    "may_promote": False,
}

print(json.dumps({
    "v0305_readiness_verifier_revalidates_versioned_skill_evidence": "pass",
    "v0305_versioned_module_drift_blocks_handoff": "pass",
    "v0305_new_stale_pin_blocks_handoff": "pass",
    "v0305_semantic_versioned_evidence_tamper_rejected": "pass",
    "v0305_legacy_verification_without_versioned_evidence_preserved": "pass",
    "v0305_versioned_revalidation_deterministic": "pass",
    "v0305_versioned_revalidation_has_no_execution_authority": "pass"
}, indent=2))
