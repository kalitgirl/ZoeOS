"""Pinned replay regression suite, selected by the runtime versioned smoke glob."""
from __future__ import annotations

import copy
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import smoke_test_v0940p9_safe_step_preparation as fixtures
from zoeos_integration.safe_step_preparation import SafeStepPreparationError, recompute_preparation_fingerprint


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8", errors="backslashreplace")


def reseal(packet):
    payload = copy.deepcopy(packet)
    payload.pop("fingerprint_sha256", None)
    payload["outcome_record_template"].pop("preparation_fingerprint_sha256", None)
    digest = hashlib.sha256(canonical(payload)).hexdigest()
    packet["fingerprint_sha256"] = digest
    packet["outcome_record_template"]["preparation_fingerprint_sha256"] = digest
    return packet


def reseal_anchor(anchor):
    anchor["fingerprint_sha256"] = hashlib.sha256(canonical(
        {key: value for key, value in anchor.items() if key != "fingerprint_sha256"}
    )).hexdigest()
    return anchor


class PreparationVerifierTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SafeStepPreparationTests()
        temp, self.root, self.artifact, self.checksum = self.fixture.make_root()
        self.addCleanup(temp.cleanup)
        self.before = self.snap("a" * 40)
        (self.root / "zoeos_integration/core.py").write_text("VALUE = 2\n", encoding="utf-8")
        self.after = self.snap("b" * 40)
        self.packet = self.fixture.prepare(self.before, self.after)
        self.pins = {
            "expected_preparation_fingerprint": self.packet["fingerprint_sha256"],
            "expected_previous_fingerprint": self.before["fingerprint_sha256"],
            "expected_current_fingerprint": self.after["fingerprint_sha256"],
        }

    def verifier(self):
        name = "zoeos_integration.safe_step_preparation_verifier"
        self.assertIsNotNone(importlib.util.find_spec(name), "Pinned packet verifier is not implemented")
        return importlib.import_module(name)

    def snap(self, commit):
        return self.fixture.snap(self.root, self.artifact, self.checksum, commit)

    def verify(self, packet=None, before=None, after=None, **overrides):
        return self.verifier().verify_safe_step_preparation(
            self.packet if packet is None else packet,
            self.before if before is None else before,
            self.after if after is None else after,
            **(self.pins | overrides),
        )

    def test_public_verifier_reconstructs_a_pinned_packet(self):
        result = self.verify()
        self.assertEqual(canonical(result), canonical(self.packet))
        self.assertEqual(result["next_safe_action"], "review_delta_and_run_declared_validation")
        self.assertEqual(canonical(result), canonical(self.verify()))

    def test_returns_detached_data_without_mutating_inputs(self):
        inputs = copy.deepcopy((self.packet, self.before, self.after))
        result = self.verify()
        result["authority"]["may_execute_commands"] = True
        result["delta"]["modified"].append("invented.py")
        self.assertEqual(inputs, (self.packet, self.before, self.after))

    def test_unchanged_packet_retains_advisory_status(self):
        packet = self.fixture.prepare(self.before, self.before)
        result = self.verify(packet, after=self.before,
                             expected_preparation_fingerprint=packet["fingerprint_sha256"],
                             expected_current_fingerprint=self.before["fingerprint_sha256"])
        self.assertEqual(result["delta"]["change_count"], 0)
        self.assertEqual(result["status"], "ready_for_review_only_preparation")

    def test_protected_history_evidence_verifies_but_stays_blocked(self):
        for digest_change in (False, True):
            with self.subTest(digest_change=digest_change):
                if digest_change:
                    payload = json.loads(self.artifact.read_text())
                    payload["name"] = "rewritten history"
                    data = canonical(payload) + b"\n"
                    self.artifact.write_bytes(data)
                    self.checksum.write_text(hashlib.sha256(data).hexdigest() + "  " + self.artifact.name + "\n")
                else:
                    (self.artifact.parent / "CHANGELOG.txt").write_text("changed history\n")
                after = self.snap("c" * 40)
                packet = self.fixture.prepare(self.before, after)
                result = self.verify(packet, after=after,
                    expected_preparation_fingerprint=packet["fingerprint_sha256"],
                    expected_current_fingerprint=after["fingerprint_sha256"])
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(result["block_reason"], "immutable_stable_history_changed")
                self.assertIs(result["authority"]["may_execute_commands"], False)

    def test_each_retained_pin_is_required_canonical_hex(self):
        for field in self.pins:
            for value in (None, True, 0, 1.0, [], {}, "", "A" * 64, "g" * 64, "a" * 63, "a" * 65):
                with self.subTest(field=field, value=value), self.assertRaises(SafeStepPreparationError):
                    self.verify(**{field: value})

    def test_each_wrong_well_formed_pin_fails(self):
        for field in self.pins:
            with self.subTest(field=field), self.assertRaises(SafeStepPreparationError):
                self.verify(**{field: "0" * 64})

    def test_changed_packet_without_rehash_is_rejected(self):
        packet = copy.deepcopy(self.packet)
        packet["required_validation"] = []
        with self.assertRaises(SafeStepPreparationError):
            self.verify(packet)

    def test_coherently_rehashed_packet_cannot_replace_retained_evidence(self):
        packet = copy.deepcopy(self.packet)
        packet["required_validation"] = []
        reseal(packet)
        self.assertEqual(recompute_preparation_fingerprint(packet), packet["fingerprint_sha256"])
        with self.assertRaises(SafeStepPreparationError):
            self.verify(packet)

    def test_replay_rejects_resealed_semantic_changes_even_with_supplied_new_pin(self):
        mutations = [
            (("required_validation",), []), (("status",), "approved"),
            (("authority", "may_execute_commands"), True),
            (("authority", "may_execute_commands"), 0),
            (("authority", "may_merge"), 0.0),
            (("learning_hook", "admission_state"), "accepted"),
            (("learning_hook", "persistence_authority"), True),
            (("outcome_record_template", "result"), "success"),
            (("change_categories", "integration"), []),
            (("delta", "change_count"), 1.0),
            (("delta", "fingerprint_sha256"), "0" * 64),
            (("repository_commit_matches_tree_verified",), True),
            (("current_repository_commit_sha",), "e" * 40),
            (("next_safe_action",), "execute_now"),
        ]
        for keys, value in mutations:
            with self.subTest(keys=keys, value=value):
                packet = copy.deepcopy(self.packet)
                target = packet
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                reseal(packet)
                with self.assertRaises(SafeStepPreparationError):
                    self.verify(packet, expected_preparation_fingerprint=packet["fingerprint_sha256"])

    def test_unknown_fields_are_not_discarded(self):
        for location in ((), ("authority",), ("delta",), ("outcome_record_template",)):
            with self.subTest(location=location):
                packet = copy.deepcopy(self.packet)
                target = packet
                for key in location:
                    target = target[key]
                target["unrecognised_field"] = False
                reseal(packet)
                with self.assertRaises(SafeStepPreparationError):
                    self.verify(packet, expected_preparation_fingerprint=packet["fingerprint_sha256"])

    def test_missing_packet_fields_are_rejected(self):
        for field in self.packet:
            with self.subTest(field=field):
                packet = copy.deepcopy(self.packet)
                del packet[field]
                with self.assertRaises(SafeStepPreparationError):
                    self.verify(packet)

    def test_anchor_tampering_is_rejected_with_and_without_rehash(self):
        for which in ("before", "after"):
            for rehash in (False, True):
                with self.subTest(which=which, rehash=rehash):
                    anchor = copy.deepcopy(getattr(self, which))
                    anchor["current_repository_commit_sha"] = "d" * 40
                    if rehash:
                        reseal_anchor(anchor)
                    with self.assertRaises(SafeStepPreparationError):
                        self.verify(**{which: anchor})

    def test_anchor_aliases_cannot_be_laundered_through_the_producer(self):
        cases = [(("authority", "may_execute_commands"), 0),
                 (("repository_commit_matches_tree_verified",), True),
                 (("repository_commit_matches_tree_verified",), 0),
                 (("repository_commit_role",), "verified"),
                 (("repository_head_is_separate_from_stable_release_identity",), 1),
                 (("learning_hook", "persistence_authority"), True),
                 (("file_count",), float(self.after["file_count"])),
                 (("total_bytes",), float(self.after["total_bytes"]))]
        for keys, value in cases:
            with self.subTest(keys=keys, value=value):
                anchor = copy.deepcopy(self.after)
                target = anchor
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = value
                reseal_anchor(anchor)
                # Historical snapshot/producer checks accept these Python aliases
                # or metadata values; the new consumer must reject them even
                # when the entire packet and all supplied pins are consistent.
                packet = self.fixture.prepare(self.before, anchor)
                with self.assertRaisesRegex(SafeStepPreparationError, "verification_anchor_"):
                    self.verify(packet, after=anchor,
                        expected_preparation_fingerprint=packet["fingerprint_sha256"],
                        expected_current_fingerprint=anchor["fingerprint_sha256"])

    def test_commit_only_change_remains_an_external_reference(self):
        after = copy.deepcopy(self.after)
        after["current_repository_commit_sha"] = "c" * 40
        reseal_anchor(after)
        packet = self.fixture.prepare(self.before, after)
        result = self.verify(packet, after=after,
            expected_preparation_fingerprint=packet["fingerprint_sha256"],
            expected_current_fingerprint=after["fingerprint_sha256"])
        self.assertEqual(result["current_repository_commit_sha"], "c" * 40)
        self.assertIs(result["repository_commit_matches_tree_verified"], False)

    def test_stale_packet_cannot_bind_to_new_current_snapshot(self):
        (self.root / "zoeos_integration/core.py").write_text("VALUE = 3\n")
        after = self.snap("c" * 40)
        with self.assertRaises(SafeStepPreparationError):
            self.verify(after=after, expected_current_fingerprint=after["fingerprint_sha256"])

    def test_json_roundtrip_key_order_and_unicode_are_preserved(self):
        (self.root / "tests/test_caf\u00e9.py").write_text("assert True\n")
        after = self.snap("c" * 40)
        packet = self.fixture.prepare(self.before, after)
        packet = dict(reversed(list(json.loads(json.dumps(packet)).items())))
        result = self.verify(packet, after=after,
            expected_preparation_fingerprint=packet["fingerprint_sha256"],
            expected_current_fingerprint=after["fingerprint_sha256"])
        self.assertEqual(canonical(result), canonical(packet))

    def test_non_json_objects_and_nonfinite_values_are_rejected(self):
        for value in ((), {1: "key"}, float("nan"), float("inf"), b"bytes", object()):
            with self.subTest(kind=type(value).__name__):
                packet = copy.deepcopy(self.packet)
                packet["extra"] = value
                with self.assertRaises(SafeStepPreparationError):
                    self.verify(packet)
        for position in range(3):
            values = [self.packet, self.before, self.after]
            values[position] = None
            with self.subTest(position=position), self.assertRaises(SafeStepPreparationError):
                self.verifier().verify_safe_step_preparation(*values, **self.pins)

    def test_cyclic_deep_and_oversized_transfers_fail_closed(self):
        module = self.verifier()
        cycle = []; cycle.append(cycle)
        deep = []
        for _ in range(module.MAX_TRANSFER_DEPTH + 2):
            deep = [deep]
        for value in (cycle, deep, "x" * (module.MAX_TRANSFER_BYTES + 1),
                      [None] * (module.MAX_TRANSFER_NODES + 1)):
            with self.subTest(kind=type(value).__name__):
                packet = copy.deepcopy(self.packet)
                packet["extra"] = value
                with self.assertRaises(SafeStepPreparationError):
                    self.verify(packet)

    def test_encoded_byte_limit_counts_escaped_characters(self):
        packet = copy.deepcopy(self.packet)
        packet["extra"] = "\x00" * (self.verifier().MAX_TRANSFER_BYTES // 6 + 1)
        with self.assertRaisesRegex(SafeStepPreparationError, "verification_transfer_too_large"):
            self.verify(packet)

    def test_large_integers_fail_before_json_conversion(self):
        packet = copy.deepcopy(self.packet)
        packet["extra"] = 2 ** 65
        with self.assertRaisesRegex(SafeStepPreparationError, "verification_integer_out_of_range"):
            self.verify(packet)

    def test_no_file_io_or_execution_and_no_new_authority(self):
        module = self.verifier()
        with patch("builtins.open", side_effect=AssertionError("file access")), \
             patch("pathlib.Path.open", side_effect=AssertionError("file access")), \
             patch("subprocess.run", side_effect=AssertionError("command execution")), \
             patch("socket.socket", side_effect=AssertionError("network access")):
            result = module.verify_safe_step_preparation(self.packet, self.before, self.after, **self.pins)
        for key, value in result["authority"].items():
            if key != "mode":
                self.assertIs(value, False)
        self.assertEqual(result["learning_hook"]["admission_state"], "candidate_only")

    def test_snapshot_replay_does_not_claim_live_filesystem_freshness(self):
        (self.root / "zoeos_integration/core.py").write_text("VALUE = 99\n")
        # Old retained inputs remain replayable evidence, never a current-state approval.
        result = self.verify()
        self.assertEqual(canonical(result), canonical(self.packet))
        self.assertNotIn("live_state_revalidated", result)
        self.assertIs(result["authority"]["may_execute_commands"], False)


if __name__ == "__main__":
    unittest.main()
