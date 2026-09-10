"""Behavioral integration tests against real existing ZoeOS components, offline."""
import ast
import hashlib
import json
import shutil
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from zoeos_integration.safe_step_orchestrator import (
    AUTHORITY, SafeStepError, canonical, prepare_safe_step, verify_safe_step_package,
)

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "0bca21c5feab8e1beaf505f7dd7919468d82dddc"
OTHER_COMMIT = "1" * 40


class SafeStepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / "project"
        shutil.copytree(ROOT, cls.root, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", ".zoeos_runtime", ".pytest_cache"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def prepare(self, **kwargs):
        options = dict(repository_commit_sha=COMMIT, touched_files=["zoeos_integration/change_plan.py"])
        options.update(kwargs)
        return prepare_safe_step(self.root, **options)

    def verify(self, package, **kwargs):
        options = dict(current_repository_commit_sha=COMMIT,
                       expected_fingerprint_sha256=package["fingerprint_sha256"])
        options.update(kwargs)
        return verify_safe_step_package(self.root, package, **options)

    @contextmanager
    def altered(self, name, value):
        path = self.root / name
        before = path.read_bytes() if path.exists() else None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else value.encode())
        try:
            yield path
        finally:
            if before is None:
                path.unlink()
            else:
                path.write_bytes(before)

    def test_real_end_to_end_preparation(self):
        result = self.prepare()
        self.assertTrue(result["prepared_for_trusted_review"], result["blockers"])
        self.assertEqual(result["blockers"], [])
        self.assertTrue(result["evidence"]["readiness_verification"]["ready_for_self_change_preflight_handoff"])
        self.assertTrue(result["evidence"]["handoff_freshness"]["fresh_for_self_change_preflight"])
        self.assertTrue(result["evidence"]["preflight"]["report"]["ready_to_stage"])
        self.assertTrue(result["evidence"]["change_impact_seal"]["valid_for_trusted_build_handoff"])
        self.assertEqual(result["authority"], AUTHORITY)
        self.assertTrue(self.verify(result)["ok"])

    def test_deterministic_json_roundtrip(self):
        a = self.prepare()
        self.assertEqual(a, self.prepare())
        self.assertTrue(self.verify(json.loads(json.dumps(a)))["ok"])

    def test_required_tests_are_derived_not_fabricated(self):
        result = self.prepare(touched_files=["zoeos_integration/next_step_proposal.py"])
        tests = result["validation_plan"]["test_paths"]
        self.assertIn("tests/smoke_test_v03014_next_step_proposal.py", tests)
        self.assertIn("tests/smoke_test_v03011_change_impact.py", tests)
        self.assertEqual(result["validation_plan"]["required_guard_checks"], ["compile", "smoke"])
        self.assertFalse(result["validation_plan"]["tests_executed"])
        self.assertFalse(result["edits_applied"])
        self.assertFalse(result["rollback_plan"]["automatic"])

    def test_content_drift_invalidates_package(self):
        package = self.prepare()
        path = self.root / "zoeos_integration/change_plan.py"
        with self.altered("zoeos_integration/change_plan.py", path.read_bytes() + b"\n# changed\n"):
            self.assertFalse(self.verify(package)["ok"])

    def test_test_source_drift_invalidates_package(self):
        package = self.prepare()
        name = "tests/smoke_test_v03011_change_impact.py"
        with self.altered(name, (self.root / name).read_bytes() + b"\n# test changed\n"):
            self.assertFalse(self.verify(package)["ok"])

    def test_test_deletion_invalidates_package(self):
        package = self.prepare()
        path = self.root / "tests/smoke_test_v03011_change_impact.py"
        before = path.read_bytes()
        try:
            path.unlink()
            self.assertFalse(self.verify(package)["ok"])
        finally:
            path.write_bytes(before)

    def test_planner_drift_invalidates_package(self):
        package = self.prepare()
        name = "NEXT_STEP_CAPABILITY_BACKLOG.json"
        backlog = json.loads((self.root / name).read_text())
        backlog["candidates"][0]["score"] -= 1
        with self.altered(name, json.dumps(backlog)):
            self.assertFalse(self.verify(package)["ok"])

    def test_policy_drift_invalidates_package(self):
        package = self.prepare()
        name = "SAFE_STEP_ORCHESTRATOR_POLICY.json"
        policy = json.loads((self.root / name).read_text())
        policy["version"] = "1.0.1"
        with self.altered(name, json.dumps(policy)):
            self.assertFalse(self.verify(package)["ok"])

    def test_repository_commit_drift(self):
        result = self.verify(self.prepare(), current_repository_commit_sha=OTHER_COMMIT)
        self.assertFalse(result["ok"])
        self.assertIn("repository_commit_drift", result["blockers"])

    def test_expected_fingerprint_is_independent(self):
        package = self.prepare()
        trusted = package["fingerprint_sha256"]
        package["success_criteria"] = ["pretend success"]
        material = dict(package)
        material.pop("fingerprint_sha256")
        package["fingerprint_sha256"] = hashlib.sha256(canonical(material)).hexdigest()
        self.assertFalse(self.verify(package, expected_fingerprint_sha256=trusted)["ok"])
        # Even with a newly supplied digest, independent recomputation rejects it.
        self.assertFalse(self.verify(package)["ok"])

    def test_authority_and_false_execution_claims_rejected(self):
        for field in ("may_execute_commands", "may_edit_files", "may_stage_or_push", "may_merge", "may_promote"):
            package = self.prepare()
            package["authority"][field] = True
            self.assertFalse(self.verify(package)["ok"])
        package = self.prepare()
        package["validation_plan"]["tests_executed"] = True
        self.assertFalse(self.verify(package)["ok"])

    def test_blocked_scope_stays_blocked(self):
        package = self.prepare(touched_files=["README.md"])
        self.assertFalse(package["prepared_for_trusted_review"])
        self.assertFalse(self.verify(package)["ok"])
        self.assertTrue(any("target_outside_allowed_scope" in x for x in package["blockers"]))

    def test_path_escape_secret_and_ambiguous_paths(self):
        for name in ("../outside.py", "/tmp/outside.py", "C:/outside.py", "tests/../outside.py",
                     "tests//ambiguous.py", "tests/./ambiguous.py", "tests\\file.py", ".env",
                     "tests/private.key", "tests/credentials.py", "tests/xx\x00.py"):
            with self.subTest(name=name), self.assertRaises(SafeStepError):
                self.prepare(touched_files=[name])

    def test_symlink_target_and_parent_rejected(self):
        outside = Path(self.tmp.name) / "outside.py"
        outside.write_text("never read")
        link = self.root / "tests/link.py"
        link.symlink_to(outside)
        try:
            with self.assertRaises(SafeStepError):
                self.prepare(touched_files=["tests/link.py"])
        finally:
            link.unlink()
        directory = self.root / "tests/linked"
        directory.symlink_to(self.tmp.name, target_is_directory=True)
        try:
            with self.assertRaises(SafeStepError):
                self.prepare(touched_files=["tests/linked/outside.py"])
        finally:
            directory.unlink()

    def test_no_empty_scope_no_oversized_scope_no_string_iterable(self):
        for files in ([], "zoeos_integration/change_plan.py", [f"tests/file{i}.py" for i in range(13)]):
            with self.assertRaises(SafeStepError):
                self.prepare(touched_files=files)
        with self.assertRaises(SafeStepError):
            self.prepare(repository_commit_sha="main")

    def test_missing_test_blocks_and_new_source_can_be_planned(self):
        with self.assertRaises(SafeStepError):
            self.prepare(additional_tests=["tests/does_not_exist.py"])
        package = self.prepare(touched_files=["zoeos_integration/future_module.py"])
        self.assertTrue(package["prepared_for_trusted_review"], package["blockers"])
        self.assertIn("zoeos_integration/future_module.py", package["evidence"]["source_snapshot"]["missing"])
        with self.altered("zoeos_integration/future_module.py", "# newly appeared\n"):
            self.assertFalse(self.verify(package)["ok"])

    def test_no_file_writes_or_execution(self):
        def files():
            return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in self.root.rglob("*") if p.is_file()}
        before = files()
        package = self.prepare()
        self.verify(package)
        self.assertEqual(before, files())
        tree = ast.parse((ROOT / "zoeos_integration/safe_step_orchestrator.py").read_text())
        imports = {n.names[0].name for n in ast.walk(tree) if isinstance(n, ast.Import)}
        self.assertTrue(imports.isdisjoint({"subprocess", "os", "importlib", "socket", "requests"}))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, ("exec", "eval", "__import__"))

    def test_duplicate_policy_keys_rejected(self):
        name = "SAFE_STEP_ORCHESTRATOR_POLICY.json"
        raw = (self.root / name).read_text().replace('"max_touched_files": 12', '"max_touched_files": 12, "max_touched_files": 1')
        with self.altered(name, raw), self.assertRaises(SafeStepError):
            self.prepare()

    def test_corrupt_learning_blocks_without_repairing_it(self):
        with self.altered("EXECUTION_LEARNING.jsonl", "not-json\n"):
            package = self.prepare()
            self.assertFalse(package["prepared_for_trusted_review"])
            self.assertIn("execution_learning_corrupt", package["blockers"])
            self.assertEqual((self.root / "EXECUTION_LEARNING.jsonl").read_text(), "not-json\n")

    def test_missing_proposal_input_blocks(self):
        name = "NEXT_STEP_CAPABILITY_BACKLOG.json"
        backlog = json.loads((self.root / name).read_text())
        # Use a deliberately pending fixture, independent of which real
        # backlog capabilities have been completed by later releases.
        backlog["candidates"].append({
            "proposal_id": "test_missing_proposal_input",
            "title": "Exercise missing proposal input",
            "reason": "Verify that required inputs block preparation.",
            "risk": "low",
            "success_condition": "Preparation reports the missing input.",
            "required_inputs": ["docs/missing_input.json"],
            "completion_markers": ["docs/test_missing_input_completion.json"],
            "completion_checks": [{"kind": "nonempty", "path": "docs/test_missing_input_completion.json"}],
            "score": 100,
            "executable": False,
        })
        with self.altered(name, json.dumps(backlog)):
            package = self.prepare()
            self.assertEqual(package["proposal_id"], "test_missing_proposal_input")
            self.assertFalse(package["prepared_for_trusted_review"])
            self.assertIn("missing_proposal_input:docs/missing_input.json", package["blockers"])

    def test_policy_cannot_grant_commands(self):
        name = "SAFE_STEP_ORCHESTRATOR_POLICY.json"
        policy = json.loads((self.root / name).read_text())
        policy["authority"]["may_execute_commands"] = True
        with self.altered(name, json.dumps(policy)), self.assertRaises(SafeStepError):
            self.prepare()


if __name__ == "__main__":
    unittest.main(verbosity=2)
