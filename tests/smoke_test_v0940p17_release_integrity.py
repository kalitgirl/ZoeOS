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


EXPECTED_P16_SHA256 = "bf01e7df15f96b914ed1b3a914c7559dc5559dd2b5890a2ab498d458d054a3ed"
EXPECTED_P17_SHA256 = "1dbe200d91e7b054c3902cf48e1d495ab8d290dee2f507891174be6b18d669de"
EXPECTED_IMPLEMENTATION_HEAD = "f9243eddbf9cff8dac4cd22e39245ef538f97b22"
P16 = ROOT / "releases/v0.94.0-p16/ZoeOS_v0.94.0-p16_stable_step.json"
P17_DIR = ROOT / "releases/v0.94.0-p17"
P17 = P17_DIR / "ZoeOS_v0.94.0-p17_stable_step.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    actual_p16 = sha256(P16)
    assert actual_p16 == EXPECTED_P16_SHA256, (actual_p16, EXPECTED_P16_SHA256)

    actual_p17 = sha256(P17)
    print("p17 artifact sha256:", actual_p17)
    assert actual_p17 == EXPECTED_P17_SHA256, (actual_p17, EXPECTED_P17_SHA256)

    checksum_line = (P17_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").strip()
    assert checksum_line == f"{EXPECTED_P17_SHA256}  {P17.name}", checksum_line

    artifact = json.loads(P17.read_text(encoding="utf-8"))
    assert artifact["schema"] == "zoeos.stable-maintenance-step.v1"
    assert artifact["version"] == "0.94.0-p17"
    assert artifact["status"] == "packaged_candidate_requires_exact_repository_validation"
    assert artifact["stable_base"] == {
        "artifact": "releases/v0.94.0-p16/ZoeOS_v0.94.0-p16_stable_step.json",
        "artifact_sha256": EXPECTED_P16_SHA256,
        "immutable": True,
        "version": "0.94.0-p16",
    }
    assert artifact["authority_added"] is False
    assert artifact["authority"]
    assert all(value is False for value in artifact["authority"].values())
    assert artifact["next_safe_step_preparation"]["promotion_authority"] is False
    assert artifact["orchestration_contract"]["bounded_learning_write_after_verified_outcome"] is True
    assert artifact["orchestration_contract"]["caller_supplied_outcome_allowed"] is False
    assert artifact["orchestration_contract"]["owner_identity_authenticated_by_component"] is False
    assert artifact["orchestration_contract"]["remote_ci_authenticated_by_component"] is False
    assert artifact["required_validation"]

    implementation = artifact["implementation"]
    assert implementation["component"] == "StableOutcomeRecorder"
    assert implementation["implementation_head"] == EXPECTED_IMPLEMENTATION_HEAD
    assert implementation["implementation_validation"] == {
        "runtime_validation_run": 868,
        "runtime_validation_status": "success",
        "source_snapshot_run": 191,
        "source_snapshot_status": "success",
        "surfacecorrect_integration_run": 150,
        "surfacecorrect_integration_status": "success",
    }
    for relative in implementation["files"]:
        assert (ROOT / relative).is_file(), relative

    orchestrator = StableStepOrchestrator(ROOT)
    state = orchestrator.inspect_latest()
    assert state["release_number"] == 17, state
    assert state["version"] == "0.94.0-p17", state
    assert state["artifact_sha256"] == EXPECTED_P17_SHA256, state
    assert all(value is False for value in state["authority"].values())

    packet = orchestrator.prepare_next_step()
    verification = orchestrator.verify_current(packet)
    assert verification.ok, verification.to_dict()
    assert packet["state"] == "prepared_read_only"
    assert packet["stable"]["version"] == "0.94.0-p17"
    assert packet["stable"]["artifact_sha256"] == EXPECTED_P17_SHA256
    assert packet["next_step"]["validation_executed"] is False
    assert packet["authority"]["may_promote"] is False
    assert all(value is False for value in packet["authority"].values())

    coordinator = StableStepValidationCoordinator(ROOT, orchestrator=orchestrator)
    request = coordinator.prepare_request(
        packet,
        source_revision="a" * 40,
        candidate_artifact_sha256="b" * 64,
    )
    assert request["state"] == "awaiting_owner_confirmation"
    assert request["bounded_test_paths"] == [
        "tests/smoke_test_v0940p16_release_integrity.py",
        "tests/smoke_test_v0940p17_release_integrity.py",
    ]
    assert len(request["external_gates"]) == 4
    assert request["learning_hook"]["eligible_now"] is False
    assert request["learning_hook"]["journal_write_performed"] is False
    assert request["authority"]["may_execute_bounded_declared_tests_after_confirmation"] is True
    assert all(
        value is False
        for key, value in request["authority"].items()
        if key != "may_execute_bounded_declared_tests_after_confirmation"
    )

    print(json.dumps({
        "p16_base_checksum": "pass",
        "p17_artifact_checksum": "pass",
        "p17_authority": "pass",
        "p17_latest_state": "pass",
        "p17_handoff_verification": "pass",
        "p17_validation_request": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
