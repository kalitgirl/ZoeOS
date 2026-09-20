"""Real approved executor + local Git objects + durable CI registration."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from skills.evolution import ci_learning as ci
from skills.evolution.safe_evolution_proposal_engine import fingerprint
from skills.evolution.service import EvolutionRunner
from zoeos_integration.evolution_executor import HANDOFF_PATH
from zoeos_integration import evolution_executor as bridge
from zoeos_integration.zoecode_host import ZoeCodeHost, ZoeCodeHostError
from test_evolution_ci import FixtureGitHub, api_run, REPO

ROOT = Path(__file__).resolve().parents[1]


class Model:
    endpoint = "http://127.0.0.1:8089/v1/chat/completions"

    def __init__(self):
        self.test_ids = ["python_compile"]
        self.content = 'def greet():\n    return "new"\n'
        self.operation = "update"

    def generate(self, stage, payload, schema):
        if stage == "prompt_to_spec":
            return {"title": "Greeting", "goal": "Improve greeting", "acceptance_criteria": ["Compiles"],
                    "constraints": ["One file"], "out_of_scope": ["Dependencies"]}
        if stage == "change_plan":
            return {"summary": "Improve greeting", "files": [{"path": "app.py", "operation": self.operation,
                    "reason": "Requested change"}], "test_ids": self.test_ids}
        return {"summary": "Improved", "edits": [{"path": "app.py", "operation": self.operation,
                "base_sha256": payload["files"][0]["sha256"], "content": self.content}]}


class ExecutorRegistrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for path in ("modules/ZoeCode", "skills/evolution"):
            shutil.copytree(ROOT / path, self.root / path, ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / ".gitignore").write_text(".zoeos_runtime/\n__pycache__/\n*.pyc\n")
        (self.root / "app.py").write_text('def greet():\n    return "old"\n')
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("remote", "add", "origin", "https://github.com/" + REPO + ".git")
        self.base = self.commit()
        self.model = Model()
        self.host = ZoeCodeHost(self.root, model=self.model)
        self.proposal = EvolutionRunner(self.root).execute()["proposal"]

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, stderr=subprocess.DEVNULL).decode().strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture change")
        return self.git("rev-parse", "HEAD")

    def preview(self):
        return self.host.preview_evolution(self.proposal, repository=REPO, declared_paths=["app.py"])

    def apply(self):
        preview = self.preview()
        result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit", result)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())
        return preview["request_id"]

    def register(self, request_id, head):
        return self.host.register_evolution_change(request_id, candidate_head_sha=head)

    def test_approved_apply_commit_restart_registration_and_ci_learning(self):
        request_id = self.apply()
        head = self.commit()
        self.host = ZoeCodeHost(self.root, model=self.model)
        target = self.register(request_id, head)
        self.assertEqual(target["baseline_commit_sha"], self.base)
        self.assertEqual(target["candidate_head_sha"], head)
        self.assertEqual(target["autonomy_decision"], "allow")
        self.assertEqual(target["proposal_fingerprint"], self.proposal["evolution_proposal_fingerprint"])
        tracking = (self.root / ci.TRACKING_PATH).read_bytes()
        self.assertEqual(self.register(request_id, head), target)
        self.assertEqual(tracking, (self.root / ci.TRACKING_PATH).read_bytes())
        self.assertEqual(self.host.ledger.verify()["record_count"], 1)
        client = FixtureGitHub([api_run(head=head, base=self.base)])
        sync = ci.CILearningSync(self.root, client=client)
        self.assertEqual(sync.sync_once()["imported"], 1)
        self.assertEqual(sync.sync_once()["imported"], 0)
        status = EvolutionRunner(self.root).execute({"action": "status"})
        self.assertEqual(status["development_learning"][0]["ranking_adjustment"], .04)
        handoff = (self.root / HANDOFF_PATH).read_text()
        self.assertNotIn(self.model.content, handoff)
        self.assertNotIn('"signature"', handoff)
        self.assertNotIn('"nonce"', handoff)
        self.assertNotIn('"output"', handoff)

    def test_owner_rejection_and_preview_only_cannot_register(self):
        preview = self.preview()
        with self.assertRaisesRegex(ZoeCodeHostError, "explicit_confirmation"):
            self.host.apply(preview["request_id"], confirmed=False)
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.base)
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())
        self.assertIn('"old"', (self.root / "app.py").read_text())

    def test_plain_coding_apply_does_not_infer_evolution_tracking(self):
        preview = self.host.preview("register evolution " + "b" * 40, ["app.py"])
        self.assertTrue(self.host.apply(preview["request_id"], confirmed=True)["ok"])
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.commit())
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())

    def test_expired_or_replayed_approval_does_not_register(self):
        preview = self.preview()
        self.host.store._clock = lambda: preview["host_apply"]["expires_at"] + 1
        with self.assertRaisesRegex(ValueError, "proposal_not_found_or_expired"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assertFalse((self.root / HANDOFF_PATH).exists())

    def test_failed_staged_validation_does_not_register_or_mutate(self):
        self.model.content = "def broken(:\n"
        preview = self.preview()
        result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertFalse(result["ok"])
        self.assertEqual(result["evolution_registration"]["state"], "not_applied")
        self.assertIn('"old"', (self.root / "app.py").read_text())
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.base)

    def test_missing_declared_tests_are_rejected(self):
        self.model.test_ids = []
        with self.assertRaisesRegex(ValueError, "declared_tests_required"):
            self.preview()

    def test_incomplete_execution_results_cannot_register(self):
        preview = self.preview()
        with patch.object(self.host.executor, "_run_tests", return_value=[]):
            result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertTrue(result["applied"])
        self.assertEqual(result["evolution_registration"]["state"], "retention_failed")
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.commit())

    def test_invalid_executor_authorization_cannot_register(self):
        preview = self.preview()
        approval = self.host.executor.issue_approval(preview)
        approval["signature"] = "0" * 64
        with patch.object(self.host.executor, "issue_approval", return_value=approval), self.assertRaisesRegex(ValueError, "signature_invalid"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assertIn('"old"', (self.root / "app.py").read_text())
        self.assertFalse((self.root / HANDOFF_PATH).exists())

    def test_stale_or_unbound_proposal_is_rejected(self):
        for mutation in ("tamper", "source", "context"):
            with self.subTest(mutation=mutation):
                proposal = deepcopy(self.proposal)
                if mutation == "tamper":
                    proposal["selected_candidate"]["confidence"] = .01
                else:
                    if mutation == "source":
                        proposal["context"]["source_snapshot"]["fingerprint"] = "0" * 64
                    else:
                        proposal["context"] = {}
                    proposal["evolution_proposal_fingerprint"] = fingerprint({k: v for k, v in proposal.items() if k != "evolution_proposal_fingerprint"})
                with self.assertRaises(ValueError):
                    self.host.preview_evolution(proposal, repository=REPO, declared_paths=["app.py"])

    def test_preview_response_mutation_cannot_change_retained_binding(self):
        preview = self.preview()
        request_id = preview["request_id"]
        preview["evolution_binding"]["repository"] = "other/repo"
        preview["proposed_edits"][0]["content"] = "malicious"
        result = self.host.apply(request_id, confirmed=True)
        self.assertEqual(result["evolution_registration"]["state"], "awaiting_candidate_commit")
        target = self.register(request_id, self.commit())
        self.assertEqual(target["proposal_fingerprint"], self.proposal["evolution_proposal_fingerprint"])
        with self.assertRaisesRegex(ValueError, "proposal_not_found_or_expired"):
            self.host.apply(request_id, confirmed=True)

    def test_baseline_movement_before_apply_is_rejected(self):
        preview = self.preview()
        self.git("commit", "--allow-empty", "-qm", "Moved")
        with self.assertRaisesRegex(ValueError, "baseline_changed"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assertFalse(self.host.ledger.path.exists())

    def test_dirty_unrelated_file_before_apply_is_rejected(self):
        preview = self.preview()
        (self.root / ".gitignore").write_text("changed\n")
        with self.assertRaisesRegex(ValueError, "workspace_changed"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assertFalse(self.host.ledger.path.exists())

    def test_repository_identity_cannot_be_supplied_as_an_unrelated_label(self):
        with self.assertRaisesRegex(ValueError, "repository_identity_mismatch"):
            self.host.preview_evolution(self.proposal, repository="other/repo", declared_paths=["app.py"])

    def test_partial_clone_and_ambient_git_overrides_cannot_redirect_reads(self):
        with patch.dict(os.environ, {"GIT_DIR": "/no/such/repo", "GIT_INDEX_FILE": "/no/such/index"}):
            self.preview()
        self.git("config", "remote.origin.promisor", "true")
        with self.assertRaisesRegex(ValueError, "partial_clone_unsupported"):
            self.preview()

    def test_index_and_untracked_changes_are_rejected(self):
        (self.root / "extra.txt").write_text("extra")
        with self.assertRaisesRegex(ValueError, "untracked_source"):
            self.preview()
        self.git("add", "extra.txt")
        with self.assertRaisesRegex(ValueError, "index_changed"):
            self.preview()

    def test_commit_must_match_exact_parent_tree_and_object_type(self):
        request_id = self.apply()
        head = self.commit()
        for candidate in ("HEAD", head[:7], self.git("rev-parse", "HEAD^{tree}"), self.base):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                self.register(request_id, candidate)
        (self.root / "extra.txt").write_text("unapproved")
        self.git("add", "extra.txt")
        self.git("commit", "--amend", "-qm", "Extra change")
        with self.assertRaisesRegex(ValueError, "candidate_tree_mismatch"):
            self.register(request_id, self.git("rev-parse", "HEAD"))
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())
        self.register(request_id, head)  # Full immutable SHA, regardless of current branch tip.

    def test_new_file_is_bound_including_file_mode(self):
        self.git("rm", "app.py")
        self.base = self.commit()
        self.model.operation = "create"
        request_id = self.apply()
        (self.root / "app.py").chmod(0o755)
        with self.assertRaisesRegex(ValueError, "candidate_tree_mismatch"):
            self.register(request_id, self.commit())
        (self.root / "app.py").chmod(0o644)
        self.git("add", "app.py")
        self.git("commit", "--amend", "-qm", "Correct mode")
        self.register(request_id, self.git("rev-parse", "HEAD"))

    def test_extra_empty_tree_cannot_evade_whole_tree_binding(self):
        request_id = self.apply()
        head = self.commit()

        def git_input(args, data):
            return subprocess.check_output(["git", *args], input=data, cwd=self.root).strip()

        empty = git_input(["mktree"], b"")
        entries = subprocess.check_output(["git", "ls-tree", "-z", head], cwd=self.root)
        tree = git_input(["mktree", "-z"], entries + b"040000 tree " + empty + b"\textra\0")
        candidate = git_input(["commit-tree", tree.decode(), "-p", self.base], b"Extra empty tree\n").decode()
        with self.assertRaisesRegex(ValueError, "noncanonical_tree"):
            self.register(request_id, candidate)
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())

    def test_missing_or_corrupt_receipt_blocks_registration(self):
        request_id = self.apply()
        head = self.commit()
        original = self.host.ledger.path.read_bytes()
        for data in (b"", b"{}\n", original.replace(b'succeeded', b'failed')):
            self.host.ledger.path.write_bytes(data)
            with self.assertRaises(ValueError):
                self.register(request_id, head)
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())

    def test_partial_write_retries_same_commit_without_reexecuting(self):
        request_id = self.apply()
        head = self.commit()
        original = ci.register_change

        def interrupted(*args, **kwargs):
            original(*args, **kwargs)
            raise OSError("Interrupted after tracking write")

        with patch.object(ci, "register_change", side_effect=interrupted), self.assertRaises(OSError):
            self.register(request_id, head)
        self.host = ZoeCodeHost(self.root, model=self.model)
        self.assertEqual(self.register(request_id, head)["candidate_head_sha"], head)
        self.git("commit", "--amend", "-qm", "Different commit, identical tree")
        with self.assertRaisesRegex(ValueError, "candidate_already_bound"):
            self.register(request_id, self.git("rev-parse", "HEAD"))
        self.assertEqual(self.host.ledger.verify()["record_count"], 1)

    def test_handoff_corruption_symlink_and_size_limit_fail_closed(self):
        request_id = self.apply()
        head = self.commit()
        path = self.root / HANDOFF_PATH
        original = path.read_bytes()
        for content in (b"{}", original.replace(b'"allow"', b'"deny"') + b"!", b" " * (4 * 1024 * 1024 + 1)):
            path.write_bytes(content)
            with self.assertRaises(ValueError):
                self.register(request_id, head)
        path.unlink()
        target = self.root / "outside.json"
        target.write_bytes(original)
        path.symlink_to(target)
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.register(request_id, head)
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())

    def test_rehashed_failed_receipt_is_not_successful_execution(self):
        request_id = self.apply()
        head = self.commit()
        path = self.root / HANDOFF_PATH
        state = json.loads(path.read_text())
        receipt = state["records"][request_id]["receipt"]
        receipt["status"] = "failed"
        receipt["record_hash"] = fingerprint({k: v for k, v in receipt.items() if k != "record_hash"})
        state["fingerprint"] = fingerprint({k: v for k, v in state.items() if k != "fingerprint"})
        path.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError, "successful_execution_required"):
            self.register(request_id, head)
        self.assertFalse((self.root / ci.TRACKING_PATH).exists())

    def test_retention_error_keeps_truthful_applied_result(self):
        preview = self.preview()
        with patch.object(self.host.evolution, "retain", side_effect=OSError("disk failure")):
            result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertTrue(result["ok"] and result["applied"])
        self.assertEqual(result["evolution_registration"]["state"], "retention_failed")
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.commit())

    def test_handoff_capacity_blocks_new_apply_but_allows_registration_replay(self):
        request_id = self.apply()
        head = self.commit()
        with patch.object(bridge, "MAX_HANDOFFS", 1):
            self.register(request_id, head)
            self.register(request_id, head)
            self.model.content = 'def greet():\n    return "another"\n'
            self.proposal = EvolutionRunner(self.root).execute()["proposal"]
            preview = self.preview()
            with self.assertRaisesRegex(ValueError, "handoff_limit"):
                self.host.apply(preview["request_id"], confirmed=True)
            self.assertIn('"new"', (self.root / "app.py").read_text())

    def test_corrupt_ledger_blocks_before_apply(self):
        preview = self.preview()
        self.host.ledger.path.parent.mkdir(parents=True, exist_ok=True)
        self.host.ledger.path.write_text('{}\n')
        with self.assertRaisesRegex(ValueError, "journal_invalid"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assertIn('"old"', (self.root / "app.py").read_text())

    def test_receipt_write_failure_reports_already_applied_files(self):
        preview = self.preview()
        with patch.object(self.host.ledger, "append", side_effect=OSError("disk full")):
            result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertTrue(result["ok"] and result["applied"] and result["workspace_mutated"])
        self.assertEqual(result["receipt"]["state"], "retention_failed")
        self.assertEqual(result["evolution_registration"]["state"], "retention_failed")
        self.assertIn('"new"', (self.root / "app.py").read_text())
        with self.assertRaisesRegex(ValueError, "applied_handoff_required"):
            self.register(preview["request_id"], self.commit())

    def test_changed_test_registry_requires_host_reload(self):
        path = self.root / "modules/ZoeCode/v1.0.0/TRUSTED_EXECUTION_TEST_REGISTRY.json"
        registry = json.loads(path.read_text())
        registry["tests"]["python_compile"]["argv"] = [sys.executable, "-c", "raise SystemExit(9)"]
        path.write_text(json.dumps(registry))
        self.commit()
        self.proposal = EvolutionRunner(self.root).execute()["proposal"]
        with self.assertRaisesRegex(ZoeCodeHostError, "coding_runtime_changed"):
            self.preview()
        self.assertFalse(self.host.health(probe_model=False)["ok"])

    def test_changed_registry_after_preview_blocks_ordinary_apply(self):
        preview = self.host.preview("Improve greeting", ["app.py"])
        path = self.root / "modules/ZoeCode/v1.0.0/TRUSTED_EXECUTION_TEST_REGISTRY.json"
        path.write_text(path.read_text() + "\n")
        with self.assertRaisesRegex(ZoeCodeHostError, "coding_runtime_changed"):
            self.host.apply(preview["request_id"], confirmed=True)
        self.assertIn('"old"', (self.root / "app.py").read_text())
        self.assertFalse(self.host.ledger.path.exists())

    def test_different_project_roots_do_not_share_loaded_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            other_root = Path(tmp)
            shutil.copytree(self.root / "modules", other_root / "modules", ignore=shutil.ignore_patterns("__pycache__"))
            path = other_root / "modules/ZoeCode/v1.0.0/zoeos_integration/coding/execution.py"
            path.write_text(path.read_text().replace('component_version = "1.0.0"', 'component_version = "other-project"'))
            other = ZoeCodeHost(other_root, model=self.model)
            self.assertEqual(other.executor.health()["component_version"], "other-project")
            self.assertEqual(self.host.executor.health()["component_version"], "1.0.0")

    def test_failed_execution_and_failed_receipt_do_not_claim_applied(self):
        self.model.content = "def broken(:\n"
        preview = self.preview()
        with patch.object(self.host.ledger, "append", side_effect=OSError("disk full")):
            result = self.host.apply(preview["request_id"], confirmed=True)
        self.assertFalse(result["ok"] or result["applied"] or result["workspace_mutated"])
        self.assertEqual(result["error"], "staged_validation_failed")
        self.assertEqual(result["receipt"]["state"], "retention_failed")

    def test_new_host_refuses_stale_cached_module_until_process_restart(self):
        path = self.root / "modules/ZoeCode/v1.0.0/zoeos_integration/coding/execution.py"
        path.write_text(path.read_text().replace('component_version = "1.0.0"', 'component_version = "fixture-new"'))
        with self.assertRaisesRegex(ZoeCodeHostError, "coding_runtime_changed"):
            ZoeCodeHost(self.root, model=self.model)

    def test_ordinary_apply_uses_same_cross_host_lock_as_evolution(self):
        preview = self.host.preview("Improve greeting", ["app.py"])
        attempted, entered = Event(), Event()
        original = self.host.executor.apply

        def execute(*args, **kwargs):
            entered.set()
            return original(*args, **kwargs)

        def apply():
            attempted.set()
            return self.host.apply(preview["request_id"], confirmed=True)

        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(self.host.executor, "apply", side_effect=execute):
            with self.host.evolution.lock():
                future = pool.submit(apply)
                self.assertTrue(attempted.wait(5))
                blocked = not entered.wait(.15)
            result = future.result(timeout=10)
        self.assertTrue(blocked, "An ordinary apply bypassed the shared execution/receipt lock")
        self.assertTrue(result["applied"])


if __name__ == "__main__":
    unittest.main()
