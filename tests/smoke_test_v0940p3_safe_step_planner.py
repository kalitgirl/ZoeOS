from __future__ import annotations

from pathlib import Path
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.safe_step_planner import (
    MEMORY_SCHEMA,
    SafeStepPlannerError,
    _normalize_memory,
    build_plan,
    inspect_and_plan,
)


def _memory(last_result: str = "success") -> dict:
    return {
        "schema": MEMORY_SCHEMA,
        "memory_id": "fixture",
        "entries": [
            {
                "sequence": 1,
                "result": "failure",
                "evidence_id": "run-1",
                "finding": "Pinned history rejected an unsafe successor.",
                "learning_rules": ["Preserve immutable history."],
            },
            {
                "sequence": 2,
                "result": last_result,
                "evidence_id": "run-2",
                "finding": "Corrected bounded step.",
                "learning_rules": ["Require exact provenance."],
            },
        ],
    }


def _publication() -> dict:
    return {
        "status": "verified",
        "fingerprint_sha256": "a" * 64,
        "numeric_stable": {"version": "0.94.0"},
        "maintenance_chain": [
            {"version": "0.94.0-p1", "artifact_sha256": "1" * 64},
            {"version": "0.94.0-p2", "artifact_sha256": "2" * 64},
        ],
    }


def _latest() -> tuple[dict, dict]:
    return (
        {"schema": "zoeos.stable-maintenance-step.v1", "version": "0.94.0-p2"},
        {"verified": True, "actual_sha256": "2" * 64, "expected_sha256": "2" * 64},
    )


class SafeStepPlannerSmokeTests(unittest.TestCase):
    def test_verified_state_prepares_review_only_v0950(self):
        payload, verification = _latest()
        plan = build_plan(_publication(), payload, verification, _memory())
        self.assertEqual(plan["status"], "ready_for_review_only_preparation")
        self.assertEqual(plan["candidate"]["version"], "0.95.0")
        self.assertEqual(
            plan["learning_hook"]["next_safe_action"],
            "prepare_numeric_successor_manifest_for_review",
        )
        self.assertFalse(plan["authority"]["may_promote"])
        self.assertFalse(plan["authority"]["may_execute_commands"])
        self.assertIn("scan_historical_integrity_tests_for_version_pinning", plan["required_gates"])

    def test_plan_is_deterministic(self):
        payload, verification = _latest()
        first = build_plan(_publication(), payload, verification, _memory())
        second = build_plan(_publication(), payload, verification, _memory())
        self.assertEqual(first, second)

    def test_latest_failure_blocks_successor_preparation(self):
        payload, verification = _latest()
        plan = build_plan(_publication(), payload, verification, _memory("failure"))
        self.assertEqual(plan["status"], "blocked")
        self.assertIn("latest_learning_evidence_failed", plan["reason"])
        self.assertEqual(plan["learning_hook"]["next_safe_action"], "review_failed_build_evidence")

    def test_unverified_publication_contract_blocks(self):
        payload, verification = _latest()
        evidence = _publication()
        evidence["status"] = "rejected"
        plan = build_plan(evidence, payload, verification, _memory())
        self.assertEqual(plan["reason"], "publication_contract_not_verified")

    def test_unverified_latest_artifact_blocks(self):
        payload, verification = _latest()
        verification["verified"] = False
        plan = build_plan(_publication(), payload, verification, _memory())
        self.assertEqual(plan["reason"], "latest_stable_artifact_not_verified")

    def test_contract_tip_must_match_latest_stable(self):
        payload, verification = _latest()
        evidence = _publication()
        evidence["maintenance_chain"][-1]["version"] = "0.94.0-p1"
        plan = build_plan(evidence, payload, verification, _memory())
        self.assertEqual(plan["reason"], "latest_stable_not_contract_tip")

    def test_memory_sequence_must_be_contiguous(self):
        memory = _memory()
        memory["entries"][1]["sequence"] = 3
        with self.assertRaisesRegex(SafeStepPlannerError, "memory_sequence_not_contiguous"):
            _normalize_memory(memory)

    def test_memory_is_bounded(self):
        entries = [
            {"sequence": i, "result": "success", "evidence_id": f"run-{i}", "finding": "ok", "learning_rules": []}
            for i in range(1, 34)
        ]
        with self.assertRaisesRegex(SafeStepPlannerError, "memory_entries_exceed_bound"):
            _normalize_memory({"schema": MEMORY_SCHEMA, "memory_id": "too-many", "entries": entries})

    def test_repository_snapshot_integration(self):
        plan = inspect_and_plan(
            ROOT,
            "zoeos_integration/STABLE_PUBLICATION_CONTRACT_V0940P3.json",
            "releases/v0.94.0-p2/ZoeOS_v0.94.0-p2_stable_step.json",
            "releases/v0.94.0-p2/SHA256SUMS.txt",
            "zoeos_integration/SAFE_STEP_LEARNING_MEMORY_V0940P3.json",
        )
        self.assertEqual(plan["status"], "ready_for_review_only_preparation")
        self.assertEqual(plan["candidate"]["version"], "0.95.0")
        self.assertEqual(plan["memory_summary"]["failure_count"], 2)
        self.assertEqual(plan["memory_summary"]["success_count"], 3)
        self.assertFalse(plan["authority"]["may_merge"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
