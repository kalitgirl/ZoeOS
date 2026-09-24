from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skills.evolution.stable_step_orchestrator import StableStepOrchestrator
from skills.evolution.stable_validation_coordinator import StableStepValidationCoordinator


EXPECTED_P15_SHA256 = "669202da4fd36b8023b14bcf237b60615cc0041aa39d860614c653b5edf7e7ac"
EXPECTED_P16_SHA256 = "bf01e7df15f96b914ed1b3a914c7559dc5559dd2b5890a2ab498d458d054a3ed"
EXPECTED_IMPLEMENTATION_HEAD = "0e9047e4f64e151f0ee1a1abcb19b60033fda23c"
P15 = ROOT / "releases/v0.94.0-p15/ZoeOS_v0.94.0-p15_stable_step.json"
P16_DIR = ROOT / "releases/v0.94.0-p16"
P16 = P16_DIR / "ZoeOS_v0.94.0-p16_stable_step.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    actual_p15 = sha256(P15)
    assert actual_p15 == EXPECTED_P15_SHA256, (actual_p15, EXPECTED_P15_SHA256)

    actual_p16 = sha256(P16)
    print("p16 artifact sha256:", actual_p16)
    assert actual_p16 == EXPECTED_P16_SHA256, (actual_p16, EXPECTED_P16_SHA256)

    checksum_line = (P16_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").strip()
    assert checksum_line == f"{EXPECTED_P16_SHA256}  {P16.name}", checksum_line

    artifact = json.loads(P16.read_text(encoding="utf-8"))
    assert artifact["schema"] == "zoeos.stable-maintenance-step.v1"
    assert artifact["version"] == "0.94.0-p16"
    assert artifact["status"] == "packaged_candidate_requires_exact_repository_validation"
    assert artifact["stable_base"] == {
        "artifact": "releases/v0.94.0-p15/ZoeOS_v0.94.0-p15_stable_step.json",
        "artifact_sha256": EXPECTED_P15_SHA256,
        "immutable": True,
        "version": "0.94.0-p15",
    }
    assert artifact["authority_added"] is False
    assert artifact["authority"]
    assert all(value is False for value in artifact["authority"].values())
    assert artifact["next_safe_step_preparation"]["promotion_authority"] is False
    assert artifact["orchestration_contract"]["learning_write_performed"] is False
    assert artifact["orchestration_contract"]["unknown_validation_entries_fail_closed"] is True
    assert artifact["required_validation"]

    implementation = artifact["implementation"]
    assert implementation["component"] == "StableStepValidationCoordinator"
    assert implementation["implementation_head"] == EXPECTED_IMPLEMENTATION_HEAD
    expected_runs = {
        "runtime_validation_run": 822,
        "runtime_validation_status": "success",
        "source_snapshot_run": 150,
        "source_snapshot_status": "success",
        "surfacecorrect_integration_run": 104,
        "surfacecorrect_integration_status": "success",
    }
    assert implementation["implementation_validation"] == expected_runs
    for relative in implementation["files"]:
        assert (ROOT / relative).is_file(), relative

    # p16 is immutable historical evidence. Later verified releases must not make
    # this integrity check fail just because the live resolver correctly advances.
    orchestrator = StableStepOrchestrator(ROOT)
    state = orchestrator.inspect_latest()
    assert state["release_number"] >= 16, state
    assert state["version"] == f"0.94.0-p{state['release_number']}", state
    latest_artifact = ROOT / state["artifact"]
    assert latest_artifact.is_file(), state
    assert sha256(latest_artifact) == state["artifact_sha256"], state
    if state["release_number"] == 16:
        assert state["artifact_sha256"] == EXPECTED_P16_SHA256, state
    assert all(value is False for value in state["authority"].values())

    packet = orchestrator.prepare_next_step()
    verification = orchestrator.verify_current(packet)
    assert verification.ok, verification.to_dict()
    assert packet["state"] == "prepared_read_only"
    assert packet["stable"]["version"] == state["version"]
    assert packet["stable"]["artifact_sha256"] == state["artifact_sha256"]
    assert packet["next_step"]["validation_executed"] is False
    assert packet["authority"]["may_promote"] is False
    assert all(value is False for value in packet["authority"].values())

    coordinator = StableStepValidationCoordinator(ROOT, orchestrator=orchestrator)
    request = coordinator.prepare_request(
        packet,
        source_revision="a" * 40,
        candidate_artifact_sha256="b" * 64,
    )
    plan = state["required_validation"]
    expected_bounded = sorted(
        item[len("python "):]
        for item in plan
        if item.startswith("python tests/smoke_test_v") and item.endswith(".py")
    )
    assert request["state"] == "awaiting_owner_confirmation"
    assert request["bounded_test_paths"] == expected_bounded
    assert len(request["external_gates"]) == len(plan) - len(expected_bounded)
    assert request["learning_hook"]["eligible_now"] is False
    assert request["learning_hook"]["journal_write_performed"] is False
    assert request["authority"]["may_execute_bounded_declared_tests_after_confirmation"] is True
    assert all(
        value is False
        for key, value in request["authority"].items()
        if key != "may_execute_bounded_declared_tests_after_confirmation"
    )

    print(json.dumps({
        "p15_base_checksum": "pass",
        "p16_artifact_checksum": "pass",
        "p16_authority": "pass",
        "p16_forward_compatible_latest_state": "pass",
        "current_handoff_verification": "pass",
        "current_validation_request": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
