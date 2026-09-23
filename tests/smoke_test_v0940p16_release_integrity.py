from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skills.evolution.stable_step_orchestrator import StableStepOrchestrator
from skills.evolution.stable_step_validation_gate import SCHEMA, StableStepValidationGate


EXPECTED_P15_SHA256 = "669202da4fd36b8023b14bcf237b60615cc0041aa39d860614c653b5edf7e7ac"
EXPECTED_P16_SHA256 = "9294f8583bc996a72f9fdcb54e0a3e0e628814a32ec09e7fd95400b37cb25236"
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
    assert artifact["stable_base"] == {
        "artifact": "releases/v0.94.0-p15/ZoeOS_v0.94.0-p15_stable_step.json",
        "artifact_sha256": EXPECTED_P15_SHA256,
        "immutable": True,
        "version": "0.94.0-p15",
    }
    assert artifact["authority_added"] is False
    assert artifact["authority"]
    assert all(value is False for value in artifact["authority"].values())
    contract = artifact["validation_contract"]
    assert contract["plan_schema"] == SCHEMA
    assert contract["handoff_must_verify_current"] is True
    assert contract["local_steps_are_argv_only"] is True
    assert contract["shell_execution_allowed"] is False
    assert contract["external_gates_require_evidence"] is True
    assert contract["validation_executed_in_gate"] is False
    assert artifact["next_safe_step_preparation"]["promotion_authority"] is False
    learning = artifact["validation_learning"]
    assert {entry["run"] for entry in learning} == {833, 842}

    for relative in artifact["implementation"]["files"]:
        assert (ROOT / relative).is_file(), relative

    orchestrator = StableStepOrchestrator(ROOT)
    state = orchestrator.inspect_latest()
    assert state["release_number"] == 16, state
    assert state["version"] == "0.94.0-p16", state
    assert state["artifact_sha256"] == EXPECTED_P16_SHA256, state
    assert all(value is False for value in state["authority"].values())

    handoff = orchestrator.prepare_next_step()
    handoff_verification = orchestrator.verify_current(handoff)
    assert handoff_verification.ok, handoff_verification.to_dict()

    gate = StableStepValidationGate(orchestrator)
    plan = gate.prepare_validation_plan()
    plan_verification = gate.verify_current(plan)
    assert plan_verification.ok, plan_verification.to_dict()
    assert plan["schema"] == SCHEMA
    assert plan["state"] == "planned_not_executed"
    assert plan["stable"]["artifact_sha256"] == EXPECTED_P16_SHA256
    assert plan["steps"]
    assert all(step["status"] == "pending" for step in plan["steps"])
    assert all(step["executed"] is False for step in plan["steps"])
    assert all(step["execution_allowed_here"] is False for step in plan["steps"])
    assert all(value is False for value in plan["authority"].values())

    print(json.dumps({
        "p15_base_checksum": "pass",
        "p16_artifact_checksum": "pass",
        "p16_validation_contract": "pass",
        "p16_validation_learning": "pass",
        "p16_latest_state": "pass",
        "p16_validation_plan_replay": "pass",
        "p16_no_added_authority": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
