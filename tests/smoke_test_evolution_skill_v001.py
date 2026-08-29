from __future__ import annotations

import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skills.evolution.runner import main


def candidate(candidate_id, *, benefit, confidence, testability, reversibility, risk):
    return {
        "candidate_id": candidate_id,
        "title": candidate_id.replace("_", " ").title(),
        "summary": "bounded test candidate",
        "benefit": benefit,
        "confidence": confidence,
        "testability": testability,
        "reversibility": reversibility,
        "risk": risk,
        "required_tests": ["tests/smoke_test_evolution_skill_v001.py"],
        "rollback_plan": "Revert the isolated candidate change.",
        "touches_invariants": [],
    }


def run():
    health = main({"action": "health"})
    assert health["ok"] is True
    assert health["proposal_only"] is True
    assert health["repository_actions_allowed"] is False

    proposal = main({
        "action": "propose",
        "component_version": "test-head",
        "observations": [
            {"outcome": "success", "change": "isolated skill files"},
            {"outcome": "failure", "change": "stale overwrite"},
        ],
        "candidates": [
            candidate("safer_small_step", benefit=.8, confidence=.9, testability=1, reversibility=.95, risk=.1),
            candidate("risky_large_step", benefit=1, confidence=.6, testability=.5, reversibility=.4, risk=.9),
        ],
    })
    assert proposal["selected_candidate"]["candidate_id"] == "safer_small_step"
    assert proposal["repository_action_performed"] is False
    assert proposal["code_modified"] is False
    assert proposal["branch_created"] is False
    assert proposal["push_performed"] is False
    assert proposal["merge_performed"] is False
    assert proposal["promotion_performed"] is False

    verified = main({"action": "verify", "proposal": proposal})
    assert verified["ok"] is True

    tampered = copy.deepcopy(proposal)
    tampered["selected_candidate"]["score"] = 999
    rejected = main({"action": "verify", "proposal": tampered})
    assert rejected["ok"] is False
    assert "evolution_proposal_fingerprint_mismatch" in rejected["reasons"]

    print(json.dumps({
        "health": "pass",
        "proposal": "pass",
        "selected_candidate": proposal["selected_candidate"]["candidate_id"],
        "fingerprint_verification": "pass",
        "tamper_rejection": "pass"
    }))


if __name__ == "__main__":
    run()
