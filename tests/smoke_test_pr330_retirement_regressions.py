from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

import smoke_test_v0940p9_safe_step_preparation as preparation_fixtures
import smoke_test_v0940_anchor_bound_planner as planner_fixtures
from zoeos_integration.anchor_bound_planner import (
    AnchorBoundPlannerError, prepare_anchor_bound_plan, revalidate_anchor_bound_plan,
)
from zoeos_integration.project_state_anchor import diff_project_states
from zoeos_integration.safe_step_preparation import (
    SafeStepPreparationError,
    _category,
    _is_runnable_test_path,
    recompute_preparation_fingerprint,
)


def digest(value) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")).hexdigest()


class PR330RetirementRegressions(unittest.TestCase):
    def test_js_test_adjacent_artifacts_are_support_not_runnable(self):
        self.assertTrue(_is_runnable_test_path("tests/unit/widget.test.js"))
        self.assertTrue(_is_runnable_test_path("tests/unit/widget.spec.ts"))
        self.assertFalse(_is_runnable_test_path("tests/unit/widget.test.js.snap"))
        self.assertFalse(_is_runnable_test_path("tests/unit/widget.spec.ts.map"))

    def test_doc_matching_does_not_swallow_executable_source(self):
        self.assertEqual(_category("README.md"), "docs")
        self.assertEqual(_category("docs/guide.md"), "docs")
        self.assertEqual(_category("modules/changelog/parser.py"), "other_source")
        self.assertEqual(_category("readme_generator/main.py"), "other_source")

    def test_mutated_receipt_reference_is_rejected(self):
        case = preparation_fixtures.SafeStepPreparationTests()
        temp, root, artifact, checksum = case.make_root()
        try:
            snap = case.snap(root, artifact, checksum, "a" * 40)
            packet = case.prepare(snap, snap)
            tampered = copy.deepcopy(packet)
            tampered["outcome_record_template"]["preparation_fingerprint_sha256"] = "0" * 64
            with self.assertRaisesRegex(
                SafeStepPreparationError, "preparation_fingerprint_reference_mismatch"
            ):
                recompute_preparation_fingerprint(tampered)
        finally:
            temp.cleanup()

    def test_safe_step_emitted_delta_fingerprint_is_self_describing(self):
        case = preparation_fixtures.SafeStepPreparationTests()
        temp, root, artifact, checksum = case.make_root()
        try:
            before = case.snap(root, artifact, checksum, "a" * 40)
            (root / "zoeos_integration" / "core.py").write_text("VALUE = 2\n", encoding="utf-8")
            after = case.snap(root, artifact, checksum, "b" * 40)
            packet = case.prepare(before, after)
            emitted = dict(packet["delta"])
            advertised = emitted.pop("fingerprint_sha256")
            self.assertEqual(advertised, digest(emitted))
        finally:
            temp.cleanup()

    def test_anchor_bound_blocked_delta_fingerprint_is_self_describing(self):
        case = planner_fixtures.AnchorBoundPlannerTests()
        temp, root, artifact, checksum = case.make_root()
        try:
            before = case.anchor(root, artifact, checksum)
            (root / "zoeos_integration" / "component.py").write_text("VALUE = 2\n", encoding="utf-8")
            after = case.anchor(root, artifact, checksum, commit="b" * 40)
            bundle = prepare_anchor_bound_plan(planner_fixtures.advisory_plan(), before, after)
            self.assertEqual(bundle["status"], "blocked")
            emitted = dict(bundle["delta"])
            advertised = emitted.pop("fingerprint_sha256")
            self.assertEqual(advertised, digest(emitted))
        finally:
            temp.cleanup()


    def make_packet(self):
        case = preparation_fixtures.SafeStepPreparationTests()
        temp, root, artifact, checksum = case.make_root()
        self.addCleanup(temp.cleanup)
        before = case.snap(root, artifact, checksum, "a" * 40)
        return case.prepare(before, before)

    def test_runtime_workflow_explicitly_executes_this_suite(self):
        workflow = ROOT / ".github/workflows/zoeos-v081-avatar.yml"
        self.assertIn(
            "run: python tests/smoke_test_pr330_retirement_regressions.py",
            workflow.read_text(encoding="utf-8"),
        )

    def test_unittest_does_not_collect_imported_fixture_suites(self):
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(sys.modules[__name__])
        self.assertEqual(
            suite.countTestCases(), len(loader.getTestCaseNames(type(self))),
        )

    def test_complete_packet_recomputes_without_mutating_input(self):
        packet = self.make_packet()
        original = copy.deepcopy(packet)
        payload = copy.deepcopy(packet)
        payload.pop("fingerprint_sha256")
        payload["outcome_record_template"].pop("preparation_fingerprint_sha256")
        self.assertEqual(recompute_preparation_fingerprint(packet), digest(payload))
        self.assertEqual(packet, original)

    def test_missing_top_or_receipt_reference_fails_closed(self):
        for field in ("top", "receipt"):
            with self.subTest(field=field):
                packet = self.make_packet()
                if field == "top":
                    del packet["fingerprint_sha256"]
                else:
                    del packet["outcome_record_template"]["preparation_fingerprint_sha256"]
                with self.assertRaises(SafeStepPreparationError):
                    recompute_preparation_fingerprint(packet)

    def test_invalid_digest_shapes_fail_closed(self):
        for value in (None, False, 0, [], {}, "", "A" * 64, "g" * 64, "0" * 63, "0" * 65):
            with self.subTest(value=value):
                packet = self.make_packet()
                packet["fingerprint_sha256"] = value
                packet["outcome_record_template"]["preparation_fingerprint_sha256"] = value
                with self.assertRaises(SafeStepPreparationError):
                    recompute_preparation_fingerprint(packet)

    def test_missing_or_malformed_template_is_a_domain_error(self):
        for value in (None, False, [], [["result", "pending_validation"]], "invalid"):
            with self.subTest(value=value):
                packet = self.make_packet()
                packet["outcome_record_template"] = value
                with self.assertRaises(SafeStepPreparationError):
                    recompute_preparation_fingerprint(packet)
        packet = self.make_packet()
        del packet["outcome_record_template"]
        with self.assertRaises(SafeStepPreparationError):
            recompute_preparation_fingerprint(packet)

    def test_non_mapping_packet_is_a_domain_error(self):
        for packet in (None, [], "invalid", 0):
            with self.subTest(packet=packet):
                with self.assertRaises(SafeStepPreparationError):
                    recompute_preparation_fingerprint(packet)

    def test_equal_but_incorrect_references_are_rejected(self):
        packet = self.make_packet()
        packet["fingerprint_sha256"] = "0" * 64
        packet["outcome_record_template"]["preparation_fingerprint_sha256"] = "0" * 64
        with self.assertRaises(SafeStepPreparationError):
            recompute_preparation_fingerprint(packet)

    def test_payload_tampering_is_rejected_even_with_matching_references(self):
        packet = self.make_packet()
        packet["required_validation"].clear()
        with self.assertRaises(SafeStepPreparationError):
            recompute_preparation_fingerprint(packet)

    def test_document_like_source_and_dependencies_keep_owning_validation(self):
        paths = (
            "modules/readme_generator.py", "modules/CHANGELOG.py", "readme.js",
            "docs/build.py", "docs/conf.py", "docs/requirements.txt",
            "requirements.txt", "docs/CMakeLists.txt", "modules/README.md.py",
        )
        for operation in ("added", "modified", "removed"):
            with self.subTest(operation=operation):
                case = preparation_fixtures.SafeStepPreparationTests()
                temp, root, artifact, checksum = case.make_root()
                self.addCleanup(temp.cleanup)
                for relative in paths:
                    target = root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if operation != "added":
                        target.write_text("old content\n", encoding="utf-8")
                before = case.snap(root, artifact, checksum, "a" * 40)
                for relative in paths:
                    target = root / relative
                    if operation == "removed":
                        target.unlink()
                    else:
                        target.write_text("new content\n", encoding="utf-8")
                after = case.snap(root, artifact, checksum, "b" * 40)
                packet = case.prepare(before, after)
                self.assertEqual(packet["delta"][operation], sorted(paths))
                self.assertEqual(packet["change_categories"]["other_source"], sorted(paths))
                for relative in paths:
                    self.assertIn(
                        f"run owning compile/test suite for changed source path: {relative}",
                        packet["required_validation"],
                    )

    def test_real_documents_and_category_precedence_are_retained(self):
        for path in ("README", "CHANGELOG", "README.md", "CHANGELOG_v0.94.txt",
                     "docs/guide.rst", "docs/guide.adoc", "notes.markdown"):
            with self.subTest(path=path):
                self.assertEqual(_category(path), "docs")
        for path, category in (
            ("releases/source-baselines/tests/README.md", "release_evidence"),
            ("modules/demo/tests/README.md", "tests"),
            ("zoeos_integration/README.md", "integration"),
            ("skills/demo/README.md", "skills"),
            (".github/workflows/readme.yml", "workflow"),
        ):
            self.assertEqual(_category(path), category)

    def test_test_adjacent_support_artifacts_keep_owning_suite_for_all_changes(self):
        paths = ("tests/unit/widget.test.js.snap", "tests/unit/widget.spec.ts.map")
        for operation in ("added", "modified", "removed"):
            with self.subTest(operation=operation):
                case = preparation_fixtures.SafeStepPreparationTests()
                temp, root, artifact, checksum = case.make_root()
                self.addCleanup(temp.cleanup)
                for relative in paths:
                    target = root / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if operation != "added":
                        target.write_text("old\n", encoding="utf-8")
                before = case.snap(root, artifact, checksum, "a" * 40)
                for relative in paths:
                    if operation == "removed":
                        (root / relative).unlink()
                    else:
                        (root / relative).write_text("new\n", encoding="utf-8")
                after = case.snap(root, artifact, checksum, "b" * 40)
                packet = case.prepare(before, after)
                for relative in paths:
                    self.assertIn(
                        f"run owning test suite for changed test support file: {relative}",
                        packet["required_validation"],
                    )
                    self.assertNotIn(
                        f"execute changed test with repository-declared runner: {relative}",
                        packet["required_validation"],
                    )
                    self.assertNotIn(
                        f"review removed test and confirm replacement or retained coverage: {relative}",
                        packet["required_validation"],
                    )

    def test_blocked_delta_hash_source_reference_and_authority_for_all_changes(self):
        for operation in ("unchanged", "added", "modified", "removed"):
            with self.subTest(operation=operation):
                case = planner_fixtures.AnchorBoundPlannerTests()
                temp, root, artifact, checksum = case.make_root()
                self.addCleanup(temp.cleanup)
                before = case.anchor(root, artifact, checksum)
                if operation == "added":
                    (root / "zoeos_integration/new.py").write_text("VALUE = 1\n", encoding="utf-8")
                elif operation == "modified":
                    (root / "zoeos_integration/component.py").write_text("VALUE = 2\n", encoding="utf-8")
                elif operation == "removed":
                    (root / "zoeos_integration/component.py").unlink()
                after = case.anchor(root, artifact, checksum, commit="b" * 40)
                plan = planner_fixtures.advisory_plan("blocked") if operation == "unchanged" else planner_fixtures.advisory_plan()
                bundle = prepare_anchor_bound_plan(plan, before, after)
                self.assertEqual(bundle["status"], "blocked")
                delta = dict(bundle["delta"])
                advertised = delta.pop("fingerprint_sha256")
                self.assertEqual(advertised, digest(delta))
                self.assertEqual(delta["change_count"], 0 if operation == "unchanged" else 1)
                source = diff_project_states(before, after)
                self.assertEqual(bundle.get("source_delta_fingerprint_sha256"), source["fingerprint_sha256"])
                outer = dict(bundle)
                advertised_outer = outer.pop("fingerprint_sha256")
                self.assertEqual(advertised_outer, digest(outer))
                self.assertTrue(all(flag is False for flag in bundle["authority"].values()))
                with self.assertRaisesRegex(AnchorBoundPlannerError, "bundle_not_ready"):
                    revalidate_anchor_bound_plan(
                        bundle, plan, before, root,
                        stable_artifact=artifact.relative_to(root).as_posix(),
                        stable_checksum=checksum.relative_to(root).as_posix(),
                        current_repository_commit_sha="b" * 40,
                    )

    def test_ready_plan_retains_its_anchored_scalar_delta_reference(self):
        case = planner_fixtures.AnchorBoundPlannerTests()
        temp, root, artifact, checksum = case.make_root()
        self.addCleanup(temp.cleanup)
        snap = case.anchor(root, artifact, checksum)
        bundle = prepare_anchor_bound_plan(planner_fixtures.advisory_plan(), snap, snap)
        self.assertEqual(bundle["status"], "ready_for_explicit_review")
        self.assertEqual(bundle["delta_fingerprint_sha256"], diff_project_states(snap, snap)["fingerprint_sha256"])
        self.assertNotIn("delta", bundle)
        self.assertNotIn("source_delta_fingerprint_sha256", bundle)

    def test_changed_stable_digest_packet_keeps_self_describing_delta(self):
        case = preparation_fixtures.SafeStepPreparationTests()
        temp, root, artifact, checksum = case.make_root()
        self.addCleanup(temp.cleanup)
        before = case.snap(root, artifact, checksum, "a" * 40)
        payload = json.loads(artifact.read_text(encoding="utf-8"))
        payload["altered"] = True
        data = json.dumps(payload).encode("utf-8")
        artifact.write_bytes(data)
        checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {artifact.name}\n", encoding="utf-8")
        after = case.snap(root, artifact, checksum, "b" * 40)
        packet = case.prepare(before, after)
        self.assertEqual(packet["status"], "blocked")
        delta = dict(packet["delta"])
        advertised = delta.pop("fingerprint_sha256")
        self.assertEqual(advertised, digest(delta))
        self.assertEqual(recompute_preparation_fingerprint(packet), packet["fingerprint_sha256"])


if __name__ == "__main__":
    unittest.main()
