from __future__ import annotations

from copy import deepcopy
import unittest

from zoeos_integration.safe_step_evidence_recorder import (
    MEMORY_SCHEMA,
    SafeStepEvidenceRecorderError,
    build_candidate_update,
)


def _memory() -> dict:
    return {
        "schema": MEMORY_SCHEMA,
        "memory_id": "fixture",
        "entries": [
            {
                "sequence": 1,
                "result": "failure",
                "evidence_id": "run-1",
                "finding": "Unsafe attempt was rejected.",
                "learning_rules": ["Preserve immutable evidence."],
            },
            {
                "sequence": 2,
                "result": "success",
                "evidence_id": "run-2",
                "finding": "Corrected step passed.",
                "learning_rules": ["Validate exact candidate bytes."],
            },
        ],
    }


def _evidence(result: str = "success") -> dict:
    return {
        "result": result,
        "evidence_id": "run-3",
        "finding": "New exact-head validation completed.",
        "learning_rules": ["Carry exact-head validation evidence forward."],
    }


class SafeStepEvidenceRecorderSmokeTests(unittest.TestCase):
    def test_success_appends_exactly_one_review_only_candidate(self):
        receipt = build_candidate_update(_memory(), _evidence())
        candidate = receipt["candidate_memory"]
        self.assertEqual(receipt["status"], "candidate_memory_update_ready_for_review")
        self.assertEqual(len(candidate["entries"]), 3)
        self.assertEqual(candidate["entries"][-1]["sequence"], 3)
        self.assertEqual(candidate["entries"][-1]["evidence_id"], "run-3")
        self.assertEqual(
            receipt["learning_hook"]["next_safe_action"],
            "review_candidate_memory_update",
        )
        self.assertFalse(receipt["authority"]["may_persist_memory"])
        self.assertFalse(receipt["authority"]["may_execute_commands"])

    def test_failure_is_retained_and_blocks_next_step_semantically(self):
        receipt = build_candidate_update(_memory(), _evidence("failure"))
        self.assertEqual(receipt["candidate_memory"]["entries"][-1]["result"], "failure")
        self.assertEqual(
            receipt["learning_hook"]["next_safe_action"],
            "review_failed_build_evidence_before_next_step",
        )

    def test_deterministic_for_same_inputs(self):
        first = build_candidate_update(_memory(), _evidence())
        second = build_candidate_update(_memory(), _evidence())
        self.assertEqual(first, second)

    def test_input_memory_not_mutated(self):
        memory = _memory()
        original = deepcopy(memory)
        build_candidate_update(memory, _evidence())
        self.assertEqual(memory, original)

    def test_duplicate_evidence_id_rejected(self):
        evidence = _evidence()
        evidence["evidence_id"] = "run-2"
        with self.assertRaisesRegex(SafeStepEvidenceRecorderError, "duplicate_evidence_id"):
            build_candidate_update(_memory(), evidence)

    def test_caller_cannot_assign_sequence(self):
        evidence = _evidence()
        evidence["sequence"] = 99
        with self.assertRaisesRegex(
            SafeStepEvidenceRecorderError, "evidence_sequence_is_recorder_owned"
        ):
            build_candidate_update(_memory(), evidence)

    def test_noncontiguous_existing_memory_rejected(self):
        memory = _memory()
        memory["entries"][1]["sequence"] = 3
        with self.assertRaisesRegex(
            SafeStepEvidenceRecorderError, "memory_sequence_not_contiguous"
        ):
            build_candidate_update(memory, _evidence())

    def test_capacity_fails_closed(self):
        entries = [
            {
                "sequence": i,
                "result": "success",
                "evidence_id": f"run-{i}",
                "finding": "ok",
                "learning_rules": [],
            }
            for i in range(1, 33)
        ]
        memory = {"schema": MEMORY_SCHEMA, "memory_id": "full", "entries": entries}
        with self.assertRaisesRegex(SafeStepEvidenceRecorderError, "memory_entries_at_capacity"):
            build_candidate_update(memory, _evidence())

    def test_rule_deduplication_is_deterministic(self):
        evidence = _evidence()
        evidence["learning_rules"] = ["Keep the rule.", "Keep the rule."]
        receipt = build_candidate_update(_memory(), evidence)
        self.assertEqual(
            receipt["appended_evidence"]["learning_rules"], ["Keep the rule."]
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
