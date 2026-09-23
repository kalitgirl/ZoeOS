from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from skills.evolution.evolution_journal import EvolutionJournal
from skills.evolution.stable_step_orchestrator import (
    StableStepOrchestrator,
    StableStepOrchestratorError,
)


ROOT = Path(__file__).resolve().parents[1]


class StableStepFixture:
    def __init__(self, root: Path):
        self.root = root
        (root / "skills/evolution").mkdir(parents=True, exist_ok=True)
        (root / "ZOEOS_SYSTEM_MANIFEST.json").write_text('{"version":"fixture"}\n', encoding="utf-8")
        (root / "skills/evolution/manifest.json").write_text('{"id":"evolution"}\n', encoding="utf-8")

    def release(self, number: int, *, authority_added: bool = False,
                authority_value: bool = False) -> tuple[Path, str]:
        directory_version = f"v0.94.0-p{number}"
        artifact_version = f"0.94.0-p{number}"
        release = self.root / "releases" / directory_version
        release.mkdir(parents=True, exist_ok=True)
        artifact_name = f"ZoeOS_{directory_version}_stable_step.json"
        artifact_path = release / artifact_name
        artifact = {
            "schema": "zoeos.stable-maintenance-step.v1",
            "version": artifact_version,
            "repository": "fixture/ZoeOS",
            "authority_added": authority_added,
            "authority": {
                "may_edit_source": authority_value,
                "may_execute_commands": False,
                "may_merge": False,
                "may_promote": False,
            },
            "required_validation": ["python -m unittest tests.test_fixture -v"],
            "next_safe_step_preparation": {
                "next": f"Prepare bounded fixture step {number + 1}.",
                "promotion_authority": False,
            },
        }
        if number > 1:
            previous_directory_version = f"v0.94.0-p{number - 1}"
            previous = (
                self.root / "releases" / previous_directory_version /
                f"ZoeOS_{previous_directory_version}_stable_step.json"
            )
            previous_digest = hashlib.sha256(previous.read_bytes()).hexdigest()
            artifact["stable_base"] = {
                "version": f"0.94.0-p{number - 1}",
                "artifact": (
                    f"releases/{previous_directory_version}/"
                    f"ZoeOS_{previous_directory_version}_stable_step.json"
                ),
                "artifact_sha256": previous_digest,
                "immutable": True,
            }
        raw = (json.dumps(artifact, indent=2, sort_keys=True) + "\n").encode("utf-8")
        artifact_path.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        (release / "SHA256SUMS.txt").write_text(f"{digest}  {artifact_name}\n", encoding="utf-8")
        (release / "CHANGELOG.txt").write_text(f"fixture {artifact_version}\n", encoding="utf-8")
        return artifact_path, digest


class StableStepOrchestratorTests(unittest.TestCase):
    def fixture(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        fixture = StableStepFixture(root)
        fixture.release(1)
        fixture.release(2)
        return root, fixture

    def test_real_repository_latest_stable_state_is_verified_and_read_only(self):
        latest_candidates = sorted((ROOT / "releases").glob("v0.94.0-p*/ZoeOS_v0.94.0-p*_stable_step.json"))
        if latest_candidates:
            latest = max(
                latest_candidates,
                key=lambda path: int(path.parent.name.rsplit("p", 1)[1]),
            )
            print("latest stable artifact sha256:", hashlib.sha256(latest.read_bytes()).hexdigest())
        state = StableStepOrchestrator(ROOT).inspect_latest()
        self.assertGreaterEqual(state["release_number"], 14)
        self.assertTrue(state["version"].startswith("0.94.0-p"))
        self.assertEqual(len(state["artifact_sha256"]), 64)
        self.assertTrue(state["required_validation"])
        self.assertTrue(state["next_instruction"])
        self.assertTrue(state["control_state"]["files"])
        self.assertEqual(len(state["control_state"]["state_fingerprint"]), 64)
        self.assertTrue(all(value is False for value in state["authority"].values()))

    def test_prepare_is_deterministic_and_current_verification_replays_state(self):
        root, _ = self.fixture()
        orchestrator = StableStepOrchestrator(root)
        first = orchestrator.prepare_next_step()
        second = orchestrator.prepare_next_step()
        self.assertEqual(first, second)
        self.assertEqual(first["stable"]["version"], "0.94.0-p2")
        self.assertEqual(first["state"], "prepared_read_only")
        self.assertFalse(first["learning"]["available"])
        self.assertFalse(first["next_step"]["validation_executed"])
        self.assertEqual(len(first["handoff_fingerprint"]), 64)
        self.assertTrue(orchestrator.verify_current(first).ok)

    def test_tampered_stable_artifact_fails_checksum_before_handoff(self):
        root, _ = self.fixture()
        artifact = root / "releases/v0.94.0-p2/ZoeOS_v0.94.0-p2_stable_step.json"
        artifact.write_text(artifact.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(StableStepOrchestratorError, "stable_step_artifact_checksum_mismatch"):
            StableStepOrchestrator(root).prepare_next_step()

    def test_stable_artifact_cannot_add_authority(self):
        root, fixture = self.fixture()
        fixture.release(3, authority_added=True)
        with self.assertRaisesRegex(StableStepOrchestratorError, "stable_step_authority_added"):
            StableStepOrchestrator(root).prepare_next_step()

        # Repair the flag but try to smuggle a true authority bit instead.
        release = root / "releases/v0.94.0-p3"
        artifact = release / "ZoeOS_v0.94.0-p3_stable_step.json"
        data = json.loads(artifact.read_text(encoding="utf-8"))
        data["authority_added"] = False
        data["authority"]["may_edit_source"] = True
        raw = (json.dumps(data, indent=2, sort_keys=True) + "\n").encode("utf-8")
        artifact.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        (release / "SHA256SUMS.txt").write_text(f"{digest}  {artifact.name}\n", encoding="utf-8")
        with self.assertRaisesRegex(StableStepOrchestratorError, "stable_step_authority_escalation"):
            StableStepOrchestrator(root).prepare_next_step()

    def test_packet_tampering_is_rejected(self):
        root, _ = self.fixture()
        orchestrator = StableStepOrchestrator(root)
        packet = orchestrator.prepare_next_step()
        tampered = deepcopy(packet)
        tampered["next_step"]["validation_executed"] = True
        verification = orchestrator.verify_current(tampered)
        self.assertFalse(verification.ok)
        self.assertIn("stable_step_packet_not_current", verification.reasons)
        self.assertIn("stable_step_handoff_fingerprint_mismatch", verification.reasons)

    def test_verified_learning_is_bound_and_becomes_stale_after_new_outcome(self):
        root, _ = self.fixture()
        journal = EvolutionJournal(root / "evolution.json")
        journal.append(
            candidate_id="fixture_candidate",
            proposal_fingerprint="a" * 64,
            outcome="success",
            validation_passed=True,
            rollback_performed=False,
            starting_confidence=0.6,
        )
        orchestrator = StableStepOrchestrator(root, journal=journal)
        packet = orchestrator.prepare_next_step()
        self.assertTrue(packet["learning"]["available"])
        self.assertTrue(packet["learning"]["advisory_only"])
        self.assertEqual(packet["learning"]["snapshot"]["success_count"], 1)
        self.assertTrue(orchestrator.verify_current(packet).ok)

        journal.append(
            candidate_id="fixture_candidate",
            proposal_fingerprint="b" * 64,
            outcome="failure",
            validation_passed=False,
            rollback_performed=True,
            starting_confidence=0.6,
        )
        stale = orchestrator.verify_current(packet)
        self.assertFalse(stale.ok)
        self.assertIn("stable_step_packet_not_current", stale.reasons)
        self.assertIn("stable_step_handoff_fingerprint_stale", stale.reasons)

    def test_stable_base_digest_is_rechecked_not_merely_trusted(self):
        root, _ = self.fixture()
        base = root / "releases/v0.94.0-p1/ZoeOS_v0.94.0-p1_stable_step.json"
        base.write_text(base.read_text(encoding="utf-8") + " ", encoding="utf-8")
        with self.assertRaisesRegex(StableStepOrchestratorError, "stable_step_base_checksum_mismatch"):
            StableStepOrchestrator(root).prepare_next_step()


if __name__ == "__main__":
    unittest.main()
