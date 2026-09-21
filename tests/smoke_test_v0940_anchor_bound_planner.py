from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.project_state_anchor import ProjectStateAnchorError, snapshot_project_state
from zoeos_integration.anchor_bound_planner import (
    AnchorBoundPlannerError,
    prepare_anchor_bound_plan,
    revalidate_anchor_bound_plan,
    inspect_and_prepare_anchor_bound_plan,
)


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def seal(value: dict) -> dict:
    result = copy.deepcopy(value)
    result["fingerprint_sha256"] = hashlib.sha256(canonical(result)).hexdigest()
    return result


def advisory_plan(status: str = "ready_for_review_only_preparation") -> dict:
    return seal({
        "schema": "zoeos.safe-step-plan.v1",
        "status": status,
        "candidate": {
            "version": "0.95.0",
            "kind": "numeric_stable_candidate",
            "base_numeric_stable_version": "0.94.0",
            "base_maintenance_version": "0.94.0-p8",
            "base_maintenance_sha256": "d056e5bcda26877113ba597f5799b25af61a158554722f303ac93ee2e8e9510c",
        },
        "required_gates": ["run_focused_smoke_and_integrity_tests", "run_full_repository_ci_on_exact_packaged_head"],
        "authority": {
            "may_edit_files": False,
            "may_execute_commands": False,
            "may_merge": False,
            "may_promote": False,
            "may_stage_or_push": False,
        },
        "learning_hook": {
            "observed_state": "verified_history_and_bounded_learning_ready",
            "reusable_rules": ["Preserve verified failures as failures."],
            "next_safe_action": "prepare_numeric_successor_manifest_for_review",
        },
    })


class AnchorBoundPlannerTests(unittest.TestCase):
    def make_root(self):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        (root / "zoeos_integration").mkdir()
        (root / "tests").mkdir()
        (root / "zoeos_integration" / "component.py").write_text("VALUE = 1\n", encoding="utf-8")
        (root / "tests" / "smoke.py").write_text("assert True\n", encoding="utf-8")
        release = root / "releases" / "v0.94.0-p8"
        release.mkdir(parents=True)
        artifact = release / "ZoeOS_v0.94.0-p8_stable_step.json"
        source_release = Path(__file__).resolve().parents[1] / "releases" / "v0.94.0-p8"
        artifact.write_bytes((source_release / artifact.name).read_bytes())
        checksum = release / "SHA256SUMS.txt"
        checksum.write_bytes((source_release / "SHA256SUMS.txt").read_bytes())
        return temp, root, artifact, checksum

    def anchor(self, root, artifact, checksum, commit="a" * 40):
        return snapshot_project_state(
            root,
            stable_artifact=artifact.relative_to(root).as_posix(),
            stable_checksum=checksum.relative_to(root).as_posix(),
            current_repository_commit_sha=commit,
        )

    def test_unchanged_verified_anchor_binds_plan_for_review(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        current = self.anchor(root, artifact, checksum)
        result = prepare_anchor_bound_plan(advisory_plan(), retained, current)
        self.assertEqual(result["status"], "ready_for_explicit_review")
        self.assertEqual(result["stable_version"], "0.94.0-p8")
        self.assertEqual(result["project_state_fingerprint_sha256"], current["fingerprint_sha256"])
        self.assertEqual(result["plan_fingerprint_sha256"], advisory_plan()["fingerprint_sha256"])
        self.assertFalse(result["authority"]["may_execute_commands"])
        self.assertFalse(result["authority"]["may_persist_memory"])
        self.assertEqual(result["learning_hook"]["outcome"], "success")
        self.assertFalse(result["learning_hook"]["persistence_authority"])

    def test_same_inputs_are_deterministic(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        current = self.anchor(root, artifact, checksum)
        first = prepare_anchor_bound_plan(advisory_plan(), retained, current)
        second = prepare_anchor_bound_plan(advisory_plan(), retained, current)
        self.assertEqual(first, second)

    def test_project_drift_blocks_and_exposes_review_delta(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        (root / "zoeos_integration" / "component.py").write_text("VALUE = 2\n", encoding="utf-8")
        current = self.anchor(root, artifact, checksum, commit="b" * 40)
        result = prepare_anchor_bound_plan(advisory_plan(), retained, current)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reason"], "project_state_delta_requires_review")
        self.assertEqual(result["delta"]["modified"], ["zoeos_integration/component.py"])
        self.assertEqual(result["learning_hook"]["outcome"], "failure")
        self.assertEqual(result["learning_hook"]["next_safe_action"], "review_project_state_delta_before_next_step")

    def test_upstream_blocked_plan_stays_blocked(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        result = prepare_anchor_bound_plan(advisory_plan("blocked"), retained, retained)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["reason"], "upstream_plan_not_ready_for_review_only_preparation")

    def test_plan_fingerprint_tamper_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        plan["candidate"]["version"] = "9.9.9"
        with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_fingerprint_mismatch"):
            prepare_anchor_bound_plan(plan, retained, retained)

    def test_plan_authority_escalation_is_rejected_even_with_valid_fingerprint(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        plan["authority"]["may_execute_commands"] = True
        plan.pop("fingerprint_sha256")
        plan = seal(plan)
        with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_authority_escalation"):
            prepare_anchor_bound_plan(plan, retained, retained)

    def test_plan_memory_persistence_authority_escalation_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        plan["authority"]["may_persist_memory"] = True
        plan.pop("fingerprint_sha256")
        plan = seal(plan)
        with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_authority_escalation"):
            prepare_anchor_bound_plan(plan, retained, retained)

    def test_plan_stable_base_digest_must_match_current_anchor(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        plan["candidate"]["base_maintenance_sha256"] = "0" * 64
        plan.pop("fingerprint_sha256")
        plan = seal(plan)
        with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_stable_base_digest_mismatch"):
            prepare_anchor_bound_plan(plan, retained, retained)

    def test_missing_required_gates_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        plan["required_gates"] = []
        plan.pop("fingerprint_sha256")
        plan = seal(plan)
        with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_required_gates_missing"):
            prepare_anchor_bound_plan(plan, retained, retained)

    def test_tampered_anchor_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        current = copy.deepcopy(retained)
        current["file_count"] += 1
        with self.assertRaisesRegex(Exception, "snapshot_fingerprint_mismatch"):
            prepare_anchor_bound_plan(advisory_plan(), retained, current)

    def test_stable_baseline_mismatch_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        other_release = root / "releases" / "v0.94.0-p7"
        other_release.mkdir()
        other_artifact = other_release / "ZoeOS_v0.94.0-p7_stable_step.json"
        data = canonical({"schema":"zoeos.stable-maintenance-step.v1","version":"0.94.0-p7","repository":"kalitgirl/ZoeOS"}) + b"\n"
        other_artifact.write_bytes(data)
        other_checksum = other_release / "SHA256SUMS.txt"
        other_checksum.write_text(f"{hashlib.sha256(data).hexdigest()}  {other_artifact.name}\n", encoding="utf-8")
        current = self.anchor(root, other_artifact, other_checksum)
        with self.assertRaisesRegex(Exception, "snapshot_stable_baseline_mismatch"):
            prepare_anchor_bound_plan(advisory_plan(), retained, current)

    def test_revalidation_accepts_exact_bundle(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        bundle = prepare_anchor_bound_plan(advisory_plan(), retained, retained)
        verification = revalidate_anchor_bound_plan(
            bundle, advisory_plan(), retained, root,
            stable_artifact=artifact.relative_to(root).as_posix(),
            stable_checksum=checksum.relative_to(root).as_posix(),
            current_repository_commit_sha="a" * 40,
        )
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["bundle_fingerprint_sha256"], bundle["fingerprint_sha256"])
        self.assertFalse(verification["authority"]["may_execute_commands"])

    def test_revalidation_rejects_tampered_bundle(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        bundle = prepare_anchor_bound_plan(advisory_plan(), retained, retained)
        tampered = copy.deepcopy(bundle)
        tampered["stable_version"] = "0.94.0-p999"
        with self.assertRaisesRegex(AnchorBoundPlannerError, "bundle_fingerprint_mismatch"):
            revalidate_anchor_bound_plan(
                tampered, advisory_plan(), retained, root,
                stable_artifact=artifact.relative_to(root).as_posix(),
                stable_checksum=checksum.relative_to(root).as_posix(),
                current_repository_commit_sha="a" * 40,
            )

    def test_inspect_and_prepare_rescans_workspace_and_catches_drift(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        (root / "new.py").write_text("NEW = True\n", encoding="utf-8")
        result = inspect_and_prepare_anchor_bound_plan(
            root,
            plan=advisory_plan(),
            retained_anchor=retained,
            stable_artifact=artifact.relative_to(root).as_posix(),
            stable_checksum=checksum.relative_to(root).as_posix(),
            current_repository_commit_sha="b" * 40,
        )
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["delta"]["added"], ["new.py"])

    def test_inspect_and_prepare_unchanged_workspace_is_ready(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum)
        result = inspect_and_prepare_anchor_bound_plan(
            root,
            plan=advisory_plan(),
            retained_anchor=retained,
            stable_artifact=artifact.relative_to(root).as_posix(),
            stable_checksum=checksum.relative_to(root).as_posix(),
            current_repository_commit_sha="a" * 40,
        )
        self.assertEqual(result["status"], "ready_for_explicit_review")

    def test_scan_limits_rejected_before_filesystem_scan(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        bundle = prepare_anchor_bound_plan(plan, anchor, anchor)
        inputs = dict(stable_artifact=artifact.relative_to(root).as_posix(),
                      stable_checksum=checksum.relative_to(root).as_posix(),
                      current_repository_commit_sha="a" * 40)
        calls = {
            "inspect": lambda **limits: inspect_and_prepare_anchor_bound_plan(
                root, plan=plan, retained_anchor=anchor, **inputs, **limits),
            "revalidate": lambda **limits: revalidate_anchor_bound_plan(
                bundle, plan, anchor, root, **inputs, **limits),
        }
        for name, call in calls.items():
            for field, maximum in (("max_files", 10_000), ("max_total_bytes", 100_000_000)):
                for value in (maximum + 1, 0, -1, True, False, None, "100", 1.5, float(maximum)):
                    with self.subTest(entrypoint=name, field=field, value=value):
                        with patch("zoeos_integration.anchor_bound_planner.snapshot_project_state",
                                   return_value=anchor) as scanner:
                            with self.assertRaisesRegex(AnchorBoundPlannerError,
                                                        f"scan_{field}_out_of_bounds"):
                                call(**{field: value})
                            scanner.assert_not_called()

    def test_scan_ceiling_and_exact_smaller_budgets_accept_real_workspace(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        inputs = dict(stable_artifact=artifact.relative_to(root).as_posix(),
                      stable_checksum=checksum.relative_to(root).as_posix(),
                      current_repository_commit_sha="a" * 40)
        for limits in ({"max_files": 10_000, "max_total_bytes": 100_000_000},
                       {"max_files": anchor["file_count"], "max_total_bytes": anchor["total_bytes"]}):
            with self.subTest(limits=limits):
                bundle = inspect_and_prepare_anchor_bound_plan(
                    root, plan=plan, retained_anchor=anchor, **inputs, **limits)
                self.assertEqual(bundle["status"], "ready_for_explicit_review")
                result = revalidate_anchor_bound_plan(
                    bundle, plan, anchor, root, **inputs, **limits)
                self.assertTrue(result["verified"])
                self.assertTrue(result["workspace_rescanned"])

    def test_lower_scan_budgets_are_enforced_by_real_scanner(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        bundle = prepare_anchor_bound_plan(plan, anchor, anchor)
        inputs = dict(stable_artifact=artifact.relative_to(root).as_posix(),
                      stable_checksum=checksum.relative_to(root).as_posix(),
                      current_repository_commit_sha="a" * 40)
        calls = {
            "inspect": lambda **limits: inspect_and_prepare_anchor_bound_plan(
                root, plan=plan, retained_anchor=anchor, **inputs, **limits),
            "revalidate": lambda **limits: revalidate_anchor_bound_plan(
                bundle, plan, anchor, root, **inputs, **limits),
        }
        for name, call in calls.items():
            for field, budget, reason in (
                ("max_files", anchor["file_count"] - 1, "project_file_limit_exceeded"),
                ("max_total_bytes", anchor["total_bytes"] - 1, "project_total_bytes_limit_exceeded"),
            ):
                with self.subTest(entrypoint=name, field=field):
                    with self.assertRaisesRegex(ProjectStateAnchorError, reason):
                        call(**{field: budget})

    def test_ready_plan_with_reason_cannot_prepare_or_verify(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        original = prepare_anchor_bound_plan(advisory_plan(), anchor, anchor)
        inputs = dict(stable_artifact=artifact.relative_to(root).as_posix(),
                      stable_checksum=checksum.relative_to(root).as_posix(),
                      current_repository_commit_sha="a" * 40)
        for reason in ("blocked_by_review", "", None, False):
            plan = advisory_plan()
            plan.pop("fingerprint_sha256")
            plan["reason"] = reason
            plan = seal(plan)
            # Match the resealed plan so reconstruction cannot reject solely
            # because of an unrelated fingerprint mismatch.
            bundle = copy.deepcopy(original)
            bundle.pop("fingerprint_sha256")
            bundle["plan_fingerprint_sha256"] = plan["fingerprint_sha256"]
            bundle = seal(bundle)
            calls = {
                "prepare": lambda: prepare_anchor_bound_plan(plan, anchor, anchor),
                "inspect": lambda: inspect_and_prepare_anchor_bound_plan(
                    root, plan=plan, retained_anchor=anchor, **inputs),
                "revalidate": lambda: revalidate_anchor_bound_plan(
                    bundle, plan, anchor, root, **inputs),
            }
            for name, call in calls.items():
                with self.subTest(entrypoint=name, reason=reason):
                    with self.assertRaisesRegex(AnchorBoundPlannerError,
                                                "plan_ready_with_blocking_reason"):
                        call()

    def test_commit_reference_change_without_byte_drift_is_retained_not_claimed_verified(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        retained = self.anchor(root, artifact, checksum, commit="a" * 40)
        current = self.anchor(root, artifact, checksum, commit="b" * 40)
        result = prepare_anchor_bound_plan(advisory_plan(), retained, current)
        self.assertEqual(result["status"], "ready_for_explicit_review")
        self.assertEqual(result["current_repository_commit_sha"], "b" * 40)
        self.assertFalse(result["repository_commit_matches_tree_verified"])
        self.assertEqual(result["repository_commit_role"], "external_reference_only")

    def test_module_has_no_write_command_network_or_dynamic_import_authority(self):
        source = (Path(__file__).resolve().parents[1] / "zoeos_integration" / "anchor_bound_planner.py").read_text(encoding="utf-8")
        for forbidden in (
            "subprocess", "socket", "requests", "urllib", "os.system", "exec(", "eval(", "__import__(",
            ".write_text(", ".write_bytes(", "open(", "Path.write_text", "Path.write_bytes",
        ):
            self.assertNotIn(forbidden, source)

    def test_unknown_or_non_boolean_authority_is_rejected(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        for field, value in (("may_deploy", True), ("may_network", False),
                             ("may_execute_commands", 0), ("may_merge", None)):
            with self.subTest(field=field, value=value):
                plan = advisory_plan()
                plan["authority"][field] = value
                plan.pop("fingerprint_sha256")
                with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_authority_escalation"):
                    prepare_anchor_bound_plan(seal(plan), anchor, anchor)
        plan = advisory_plan()
        del plan["authority"]["may_merge"]
        plan.pop("fingerprint_sha256")
        with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_authority_escalation"):
            prepare_anchor_bound_plan(seal(plan), anchor, anchor)

    def test_actual_upstream_failure_remains_blocked_and_cannot_verify(self):
        from zoeos_integration.safe_step_planner import inspect_and_plan
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        plan = inspect_and_plan(root, "missing-contract.json", "missing.json",
                                "missing-checksum.txt", "missing-memory.json")
        self.assertEqual(plan["status"], "blocked")
        self.assertNotIn("required_gates", plan)
        anchor = self.anchor(root, artifact, checksum)
        bundle = prepare_anchor_bound_plan(plan, anchor, anchor)
        self.assertEqual(bundle["status"], "blocked")
        self.assertEqual(bundle["learning_hook"]["outcome"], "failure")
        with self.assertRaisesRegex(AnchorBoundPlannerError, "bundle_not_ready"):
            revalidate_anchor_bound_plan(
                bundle, plan, anchor, root,
                stable_artifact=artifact.relative_to(root).as_posix(),
                stable_checksum=checksum.relative_to(root).as_posix(),
                current_repository_commit_sha="a" * 40,
            )

    def test_blocked_plan_still_rejects_authority_escalation(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        plan = advisory_plan("blocked")
        plan["authority"]["may_deploy"] = True
        plan.pop("fingerprint_sha256")
        with self.assertRaisesRegex(AnchorBoundPlannerError, "plan_authority_escalation"):
            prepare_anchor_bound_plan(seal(plan), anchor, anchor)

    def test_gate_capacity_includes_mandatory_anchor_gate(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        gate = "revalidate_project_state_anchor_before_safe_step_handoff"
        for count, include_anchor, accepted in ((31, False, True), (32, False, False),
                                                (32, True, True), (33, True, False)):
            with self.subTest(count=count, include_anchor=include_anchor):
                plan = advisory_plan()
                plan["required_gates"] = [f"gate_{i}" for i in range(count)]
                if include_anchor:
                    plan["required_gates"][-1] = gate
                plan.pop("fingerprint_sha256")
                plan = seal(plan)
                if accepted:
                    bundle = prepare_anchor_bound_plan(plan, anchor, anchor)
                    self.assertEqual(len(bundle["required_gates"]), 32)
                    self.assertEqual(bundle["required_gates"].count(gate), 1)
                else:
                    with self.assertRaises(AnchorBoundPlannerError):
                        prepare_anchor_bound_plan(plan, anchor, anchor)

    def test_malformed_candidates_are_rejected_even_when_resealed(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        changes = [("version", v) for v in ("", None, 95, "0.94.0", "0.96.0",
                                             "0.95.0-rc1", "00.95.0", " 0.95.0")]
        changes += [("kind", "arbitrary"), ("kind", None),
                    ("base_numeric_stable_version", "0.93.0"),
                    ("base_numeric_stable_version", "00.94.0"),
                    ("unexpected", True)]
        for field, value in changes:
            with self.subTest(field=field, value=value):
                plan = advisory_plan()
                plan["candidate"][field] = value
                plan.pop("fingerprint_sha256")
                with self.assertRaises(AnchorBoundPlannerError):
                    prepare_anchor_bound_plan(seal(plan), anchor, anchor)
        for field in advisory_plan()["candidate"]:
            with self.subTest(missing=field):
                plan = advisory_plan()
                del plan["candidate"][field]
                plan.pop("fingerprint_sha256")
                with self.assertRaises(AnchorBoundPlannerError):
                    prepare_anchor_bound_plan(seal(plan), anchor, anchor)

    def test_revalidation_rescans_added_modified_and_removed_files(self):
        for operation in ("add", "modify", "remove"):
            with self.subTest(operation=operation):
                temp, root, artifact, checksum = self.make_root()
                self.addCleanup(temp.cleanup)
                anchor = self.anchor(root, artifact, checksum)
                plan = advisory_plan()
                bundle = prepare_anchor_bound_plan(plan, anchor, anchor)
                target = root / "zoeos_integration/component.py"
                if operation == "add":
                    (root / "new.py").write_text("CHANGED = True\n")
                elif operation == "modify":
                    target.write_text("VALUE = 2\n")
                else:
                    target.unlink()
                with self.assertRaisesRegex(AnchorBoundPlannerError, "project_state_delta_requires_review"):
                    revalidate_anchor_bound_plan(
                        bundle, plan, anchor, root,
                        stable_artifact=artifact.relative_to(root).as_posix(),
                        stable_checksum=checksum.relative_to(root).as_posix(),
                        current_repository_commit_sha="a" * 40,
                    )
                current = self.anchor(root, artifact, checksum)
                blocked = prepare_anchor_bound_plan(plan, anchor, current)
                with self.assertRaisesRegex(AnchorBoundPlannerError, "bundle_not_ready"):
                    revalidate_anchor_bound_plan(
                        blocked, plan, anchor, root,
                        stable_artifact=artifact.relative_to(root).as_posix(),
                        stable_checksum=checksum.relative_to(root).as_posix(),
                        current_repository_commit_sha="a" * 40,
                    )

    def test_revalidation_requires_workspace_not_snapshots(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        bundle = prepare_anchor_bound_plan(plan, anchor, anchor)
        with self.assertRaises(TypeError):
            revalidate_anchor_bound_plan(bundle, plan, anchor, anchor)

    def test_resealed_bundle_mutation_and_commit_reference_change_fail(self):
        temp, root, artifact, checksum = self.make_root()
        self.addCleanup(temp.cleanup)
        anchor = self.anchor(root, artifact, checksum)
        plan = advisory_plan()
        original = prepare_anchor_bound_plan(plan, anchor, anchor)
        for change in ("authority", "reason", "commit"):
            with self.subTest(change=change):
                bundle = copy.deepcopy(original)
                if change == "authority":
                    bundle["authority"]["may_persist_memory"] = True
                elif change == "reason":
                    bundle["reason"] = "blocked_by_review"
                bundle.pop("fingerprint_sha256")
                with self.assertRaises(AnchorBoundPlannerError):
                    revalidate_anchor_bound_plan(
                        seal(bundle), plan, anchor, root,
                        stable_artifact=artifact.relative_to(root).as_posix(),
                        stable_checksum=checksum.relative_to(root).as_posix(),
                        current_repository_commit_sha=("b" if change == "commit" else "a") * 40,
                    )

    def test_verified_p8_planner_path_end_to_end(self):
        from zoeos_integration.anchor_bound_planner import inspect_and_plan_from_verified_p8
        plan = inspect_and_plan_from_verified_p8(ROOT)
        self.assertEqual(plan["status"], "ready_for_review_only_preparation", plan)
        self.assertEqual(plan["candidate"]["base_maintenance_version"], "0.94.0-p8")
        self.assertEqual(plan["candidate"]["base_maintenance_sha256"],
                         advisory_plan()["candidate"]["base_maintenance_sha256"])
        artifact = "releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json"
        checksum = "releases/v0.94.0-p8/SHA256SUMS.txt"
        anchor = snapshot_project_state(ROOT, stable_artifact=artifact,
                                        stable_checksum=checksum,
                                        current_repository_commit_sha="a" * 40)
        bundle = inspect_and_prepare_anchor_bound_plan(
            ROOT, plan=plan, retained_anchor=anchor, stable_artifact=artifact,
            stable_checksum=checksum, current_repository_commit_sha="a" * 40,
        )
        self.assertEqual(bundle["status"], "ready_for_explicit_review")
        result = revalidate_anchor_bound_plan(
            bundle, plan, anchor, ROOT, stable_artifact=artifact,
            stable_checksum=checksum, current_repository_commit_sha="a" * 40,
        )
        self.assertTrue(result["verified"])
        self.assertTrue(all(value is False for value in result["authority"].values()))

    def test_verified_p8_path_rejects_bad_publication_and_learning_inputs(self):
        from zoeos_integration.anchor_bound_planner import inspect_and_plan_from_verified_p8
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for relative in ("releases", "zoeos_integration"):
                shutil.copytree(ROOT / relative, root / relative,
                                ignore=shutil.ignore_patterns("__pycache__"))
            self.assertEqual(inspect_and_plan_from_verified_p8(root)["status"],
                             "ready_for_review_only_preparation")
            memory = root / "zoeos_integration/SAFE_STEP_LEARNING_MEMORY_V0940P3.json"
            original_memory = memory.read_bytes()
            data = json.loads(original_memory)
            data["entries"][-1]["result"] = "failure"
            memory.write_text(json.dumps(data))
            self.assertEqual(inspect_and_plan_from_verified_p8(root)["status"], "blocked")
            memory.write_bytes(original_memory)
            artifact = root / "releases/v0.94.0-p8/ZoeOS_v0.94.0-p8_stable_step.json"
            artifact.write_bytes(artifact.read_bytes() + b" ")
            blocked = inspect_and_plan_from_verified_p8(root)
            self.assertEqual(blocked["status"], "blocked")
            self.assertIn("publication_contract_rejected", blocked["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
