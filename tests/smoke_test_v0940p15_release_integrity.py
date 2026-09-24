from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skills.evolution.stable_step_orchestrator import StableStepOrchestrator


EXPECTED_P14_SHA256 = "5c5dba61645be030e527aace19578baacb5a4c3f9fe4db6d48d8736deb760fa6"
EXPECTED_P15_SHA256 = "669202da4fd36b8023b14bcf237b60615cc0041aa39d860614c653b5edf7e7ac"
P14 = ROOT / "releases/v0.94.0-p14/ZoeOS_v0.94.0-p14_stable_step.json"
P15_DIR = ROOT / "releases/v0.94.0-p15"
P15 = P15_DIR / "ZoeOS_v0.94.0-p15_stable_step.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    actual_p14 = sha256(P14)
    assert actual_p14 == EXPECTED_P14_SHA256, (actual_p14, EXPECTED_P14_SHA256)

    actual_p15 = sha256(P15)
    print("p15 artifact sha256:", actual_p15)
    assert actual_p15 == EXPECTED_P15_SHA256, (actual_p15, EXPECTED_P15_SHA256)

    checksum_line = (P15_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").strip()
    assert checksum_line == f"{EXPECTED_P15_SHA256}  {P15.name}", checksum_line

    artifact = json.loads(P15.read_text(encoding="utf-8"))
    assert artifact["schema"] == "zoeos.stable-maintenance-step.v1"
    assert artifact["version"] == "0.94.0-p15"
    assert artifact["stable_base"] == {
        "artifact": "releases/v0.94.0-p14/ZoeOS_v0.94.0-p14_stable_step.json",
        "artifact_sha256": EXPECTED_P14_SHA256,
        "immutable": True,
        "version": "0.94.0-p14",
    }
    assert artifact["authority_added"] is False
    assert artifact["authority"]
    assert all(value is False for value in artifact["authority"].values())
    assert artifact["orchestration_contract"]["validation_executed_in_handoff"] is False
    assert artifact["orchestration_contract"]["learning_is_advisory_only"] is True
    assert artifact["required_validation"]
    assert artifact["next_safe_step_preparation"]["promotion_authority"] is False

    for relative in artifact["implementation"]["files"]:
        assert (ROOT / relative).is_file(), relative

    # Historical release integrity must remain valid after later stable releases are added.
    # Verify p15 exactly above, then require the live resolver to return p15 or a newer
    # checksum-verified stable release without gaining authority.
    orchestrator = StableStepOrchestrator(ROOT)
    state = orchestrator.inspect_latest()
    assert state["release_number"] >= 15, state
    assert state["version"] == f"0.94.0-p{state['release_number']}", state
    latest_artifact = ROOT / state["artifact"]
    assert latest_artifact.is_file(), state
    assert sha256(latest_artifact) == state["artifact_sha256"], state
    if state["release_number"] == 15:
        assert state["artifact_sha256"] == EXPECTED_P15_SHA256, state
    assert all(value is False for value in state["authority"].values())

    packet = orchestrator.prepare_next_step()
    verification = orchestrator.verify_current(packet)
    assert verification.ok, verification.to_dict()
    assert packet["state"] == "prepared_read_only"
    assert packet["stable"]["version"] == state["version"]
    assert packet["stable"]["artifact_sha256"] == state["artifact_sha256"]
    assert packet["next_step"]["validation_executed"] is False
    assert all(value is False for value in packet["authority"].values())

    print(json.dumps({
        "p14_base_checksum": "pass",
        "p15_artifact_checksum": "pass",
        "p15_authority": "pass",
        "p15_forward_compatible_latest_state": "pass",
        "current_deterministic_handoff": "pass",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
