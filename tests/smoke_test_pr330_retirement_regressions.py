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

from smoke_test_v0940p9_safe_step_preparation import SafeStepPreparationTests
from smoke_test_v0940_anchor_bound_planner import AnchorBoundPlannerTests, advisory_plan
from zoeos_integration.anchor_bound_planner import prepare_anchor_bound_plan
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
        case = SafeStepPreparationTests()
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
        case = SafeStepPreparationTests()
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
        case = AnchorBoundPlannerTests()
        temp, root, artifact, checksum = case.make_root()
        try:
            before = case.anchor(root, artifact, checksum)
            (root / "zoeos_integration" / "component.py").write_text("VALUE = 2\n", encoding="utf-8")
            after = case.anchor(root, artifact, checksum, commit="b" * 40)
            bundle = prepare_anchor_bound_plan(advisory_plan(), before, after)
            self.assertEqual(bundle["status"], "blocked")
            emitted = dict(bundle["delta"])
            advertised = emitted.pop("fingerprint_sha256")
            self.assertEqual(advertised, digest(emitted))
        finally:
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
