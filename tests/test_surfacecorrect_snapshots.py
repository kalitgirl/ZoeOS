"""Reference snapshot regressions with real Pillow scoring and substituted inference."""
from contextlib import ExitStack
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from skills.imagegen.tattoo_similarity import verify_tattoo_targets
from skills.imagegen.v1_editor import V1EditorConfig, _reference_entries
from skills.surfacecorrect import service
from skills.surfacecorrect.service import SurfaceCorrectError, SurfaceCorrectRunner


SERVICE = "skills.surfacecorrect.service"
EDITOR = "skills.imagegen.v1_editor"


class SurfaceCorrectSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.reference = Image.new("RGB", (32, 32), "white")
        draw = ImageDraw.Draw(self.reference)
        draw.polygon([(4, 3), (26, 8), (18, 26), (8, 21)], fill="black")
        draw.rectangle((10, 9, 15, 14), fill="white")
        self.reference_path = self.root / "tattoo reference.png"
        self.reference.save(self.reference_path)
        self.reference_bytes = self.reference_path.read_bytes()
        self.original = Image.new("RGB", (96, 64), (210, 180, 160))
        self.original.paste(self.reference, (8, 8))
        self.source = self.root / "source portrait.png"
        self.original.save(self.source)
        self.runner = SurfaceCorrectRunner(self.root / "outputs")
        self.payload = {
            "source_image": str(self.source),
            "tattoo_targets": [{
                "target_id": "arm", "reference_source": str(self.reference_path),
                "bbox": [8, 8, 40, 40],
            }],
            "seed": 42, "tattoo_similarity_threshold": 0.99,
            "tattoo_similarity_retries": 0,
        }
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch(SERVICE + ".tattoo_detail_status", return_value={"ready": True, "blockers": []}))
        config = V1EditorConfig(str(self.root), identity_adapter_path=str(self.root),
                                style_adapter_path=str(self.root), local_files_only=False)
        self.stack.enter_context(patch(EDITOR + ".V1EditorConfig.from_env", return_value=config))
        self.backend = self.stack.enter_context(patch(EDITOR + ".inpaint_with_references"))
        self.snapshot_paths = []

    def correct(self, **kwargs):
        return self.payload | {"action": "correct", "execute": True} | kwargs

    def capture_references(self, kwargs):
        for key in ("identity_references", "style_references"):
            for reference in kwargs[key]:
                self.snapshot_paths.append(Path(reference["source"]))

    def assert_cleaned(self):
        self.assertTrue(self.snapshot_paths)
        for path in self.snapshot_paths:
            self.assertFalse(path.exists(), f"Request snapshot was left behind: {path}")

    def assert_no_outputs(self):
        self.assertFalse(self.runner.runtime_root.exists() and list(self.runner.runtime_root.iterdir()))

    def assert_report_integrity(self, result, reference_source=None):
        report = json.loads(self.runner.artifact_path(result["artifact_id"], "report").read_text())
        self.assertEqual(report, result)
        serialized = json.dumps(result)
        for path in self.snapshot_paths:
            self.assertNotIn(str(path), serialized)
        self.assertEqual(result["provenance"]["reference_sha256"], [{
            "target_id": "arm", "source": reference_source or str(self.reference_path.resolve()),
            "sha256": hashlib.sha256(self.reference_bytes).hexdigest(),
        }])

        def check_fingerprints(value):
            if isinstance(value, list):
                for item in value:
                    check_fingerprints(item)
            elif isinstance(value, dict):
                if "fingerprint_sha256" in value:
                    canonical = json.dumps({key: item for key, item in value.items() if key != "fingerprint_sha256"},
                                           sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                    self.assertEqual(value["fingerprint_sha256"], hashlib.sha256(canonical.encode("utf-8")).hexdigest())
                for item in value.values():
                    check_fingerprints(item)

        check_fingerprints(result)

    def test_correction_uses_original_reference_after_file_replacement(self):
        def edit(prompt, **kwargs):
            self.capture_references(kwargs)
            Image.new("RGB", self.reference.size, "white").save(self.reference_path)
            staged = Path(kwargs["style_references"][-1]["source"])
            self.assertEqual(staged.read_bytes(), self.reference_bytes)
            return {"ok": True, "images": [self.original.copy()]}

        self.backend.side_effect = edit
        result = self.runner.execute(self.correct())
        self.assertTrue(result["verified"])
        self.assertNotEqual(self.reference_path.read_bytes(), self.reference_bytes)
        self.assert_report_integrity(result)
        self.assert_cleaned()

    def test_candidate_matching_only_replacement_reference_is_rejected(self):
        def edit(prompt, **kwargs):
            self.capture_references(kwargs)
            Image.new("RGB", self.reference.size, "white").save(self.reference_path)
            candidate = self.original.copy()
            candidate.paste(Image.new("RGB", self.reference.size, "white"), (8, 8))
            return {"ok": True, "images": [candidate]}

        self.backend.side_effect = edit
        with self.assertRaisesRegex(SurfaceCorrectError, "final tattoo-similarity"):
            self.runner.execute(self.correct())
        self.assert_cleaned()
        self.assert_no_outputs()

    def test_identity_and_style_bytes_and_order_are_bound_to_report(self):
        identity_path = self.root / "identity.png"
        style_path = self.root / "style.png"
        Image.new("RGB", (8, 12), (120, 90, 70)).save(identity_path)
        Image.new("RGB", (12, 8), (70, 90, 120)).save(style_path)
        original_bytes = {identity_path: identity_path.read_bytes(), style_path: style_path.read_bytes()}
        identities = [
            {"source": str(identity_path), "strength": 0.75, "index": 7},
            {"source": str(identity_path), "fusion_weight": 0.25, "index": 3},
        ]
        styles = [{"source": str(style_path), "strength": 0.5, "index": 9}]

        def edit(prompt, **kwargs):
            self.capture_references(kwargs)
            for path in original_bytes:
                Image.new("RGB", (2, 2), "black").save(path)
            for key, originals in (("identity_references", identities), ("style_references", styles)):
                for sent, original in zip(kwargs[key], originals):
                    self.assertEqual(Path(sent["source"]).read_bytes(), original_bytes[Path(original["source"])])
                    self.assertEqual({key: value for key, value in sent.items() if key != "source"},
                                     {key: value for key, value in original.items() if key != "source"})
            return {"ok": True, "images": [self.original.copy()]}

        self.backend.side_effect = edit
        result = self.runner.execute(self.correct(identity_references=identities, style_references=styles))
        for key, references in (("identity_reference_sha256", identities), ("style_reference_sha256", styles)):
            self.assertEqual(result["provenance"][key], [{
                "index": index, "source": str(Path(ref["source"]).resolve()),
                "sha256": hashlib.sha256(original_bytes[Path(ref["source"])]).hexdigest(),
            } for index, ref in enumerate(references)])
        self.assertEqual(identities[0]["source"], str(identity_path))
        self.assertEqual(styles[0]["source"], str(style_path))
        self.assert_report_integrity(result)
        self.assert_cleaned()

    def test_backend_failure_cleans_every_conditioning_snapshot(self):
        def fail(prompt, **kwargs):
            self.capture_references(kwargs)
            raise RuntimeError("inference failed")

        self.backend.side_effect = fail
        refs = [{"source": str(self.reference_path), "strength": 0.5}]
        with self.assertRaisesRegex(SurfaceCorrectError, "inference failed"):
            self.runner.execute(self.correct(identity_references=refs, style_references=refs))
        self.assert_cleaned()
        self.assert_no_outputs()

    def test_verify_uses_snapshot_and_records_original_path(self):
        def verify(image, targets, **kwargs):
            self.snapshot_paths.extend(Path(target["reference_source"]) for target in targets)
            Image.new("RGB", self.reference.size, "white").save(self.reference_path)
            return verify_tattoo_targets(image, targets, **kwargs)

        with patch(SERVICE + ".verify_tattoo_targets", side_effect=verify):
            result = self.runner.execute(self.payload | {"action": "verify"})
        self.assertTrue(result["verified"])
        self.backend.assert_not_called()
        self.assert_report_integrity(result)
        self.assert_cleaned()

    def test_plan_paths_and_fingerprint_are_stable_without_artifacts(self):
        first = self.runner.execute(self.payload)
        second = self.runner.execute(self.payload)
        self.assertEqual(first, second)
        self.assertEqual(first["plan"]["targets"][0]["reference_source"], str(self.reference_path.resolve()))
        canonical = json.dumps({key: value for key, value in first["plan"].items() if key != "fingerprint_sha256"},
                               sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        self.assertEqual(first["plan"]["fingerprint_sha256"], hashlib.sha256(canonical.encode("utf-8")).hexdigest())
        self.assertEqual(first["provenance"]["reference_sha256"][0]["source"], str(self.reference_path.resolve()))
        self.assertNotIn("artifact_id", first)
        self.backend.assert_not_called()
        self.assert_no_outputs()

    def test_backend_exception_reports_original_reference_path(self):
        def fail(prompt, **kwargs):
            self.capture_references(kwargs)
            raise RuntimeError("Cannot decode conditioning reference: " + kwargs["style_references"][-1]["source"])

        self.backend.side_effect = fail
        with self.assertRaises(SurfaceCorrectError) as raised:
            self.runner.execute(self.correct())
        message = str(raised.exception)
        self.assertIn(str(self.reference_path.resolve()), message)
        for path in self.snapshot_paths:
            self.assertNotIn(str(path), message)
        self.assert_cleaned()
        self.assert_no_outputs()

    def test_equal_weight_reference_sort_keeps_original_path_alias_order(self):
        first_path = self.root / "alpha.png"
        second_path = self.root / "zeta.png"
        Image.new("RGB", (8, 8), (10, 20, 30)).save(first_path)
        Image.new("RGB", (8, 8), (30, 20, 10)).save(second_path)
        references = [
            {"source": str(first_path), "strength": 0.75, "index": 1, "label": "absolute"},
            {"source": os.path.relpath(second_path), "strength": 0.75, "index": 1, "label": "relative"},
            {"source": str(self.root) + "/./alpha.png", "strength": 0.75, "index": 1, "label": "alias"},
        ]
        expected = [ref["label"] for ref in _reference_entries(references, "identity")]

        def edit(prompt, **kwargs):
            self.capture_references(kwargs)
            for key, kind in (("identity_references", "identity"), ("style_references", "style")):
                ordered = _reference_entries(kwargs[key], kind)
                self.assertEqual([ref["label"] for ref in ordered if "label" in ref], expected)
            return {"ok": True, "images": [self.original.copy()]}

        self.backend.side_effect = edit
        result = self.runner.execute(self.correct(identity_references=references, style_references=references))
        self.assertTrue(result["verified"])
        self.assert_report_integrity(result)
        self.assert_cleaned()

    def test_canonical_reference_cannot_be_rebound_after_alias_capture(self):
        replacement = self.root / "replacement.png"
        Image.new("RGB", self.reference.size, "white").save(replacement)
        original_source = str(self.reference_path)
        alias_source = str(self.root) + "/./" + self.reference_path.name
        real_image = service._image
        changed = False

        def capture(source):
            nonlocal changed
            captured = real_image(source)
            if str(source) == original_source and not changed:
                self.reference_path.unlink()
                self.reference_path.symlink_to(replacement)
                changed = True
            return captured

        def edit(prompt, **kwargs):
            self.capture_references(kwargs)
            for reference in kwargs["identity_references"] + kwargs["style_references"]:
                self.assertEqual(Path(reference["source"]).read_bytes(), self.reference_bytes)
            return {"ok": True, "images": [self.original.copy()]}

        self.backend.side_effect = edit
        target = self.payload["tattoo_targets"][0] | {"reference_source": alias_source}
        with patch(SERVICE + "._image", side_effect=capture):
            result = self.runner.execute(self.correct(
                tattoo_targets=[target], identity_references=[{"source": original_source}],
            ))
        self.assertTrue(changed)
        self.assertTrue(result["verified"])
        self.assertEqual(result["provenance"]["identity_reference_sha256"], [{
            "index": 0, "source": original_source,
            "sha256": hashlib.sha256(self.reference_bytes).hexdigest(),
        }])
        self.assert_report_integrity(result, reference_source=original_source)
        self.assert_cleaned()

    def test_temporary_root_alias_does_not_leak_into_reports(self):
        real_parent = self.root / "private-real"
        real_parent.mkdir()
        alias_parent = self.root / "private-alias"
        alias_parent.symlink_to(real_parent, target_is_directory=True)
        real_temporary_directory = tempfile.TemporaryDirectory
        aliases = []

        class AliasedTemporaryDirectory:
            def __enter__(self):
                self.temp = real_temporary_directory(prefix="request-", dir=real_parent)
                self.alias = alias_parent / Path(self.temp.name).name
                aliases.append(self.alias)
                return str(self.alias)

            def __exit__(self, *exc):
                self.temp.cleanup()

        def temporary_directory(*args, **kwargs):
            if kwargs.get("prefix") == "zoe-surfacecorrect-":
                return AliasedTemporaryDirectory()
            return real_temporary_directory(*args, **kwargs)

        def edit(prompt, **kwargs):
            self.capture_references(kwargs)
            return {"ok": True, "images": [self.original.copy()]}

        self.backend.side_effect = edit
        with patch(SERVICE + ".tempfile.TemporaryDirectory", side_effect=temporary_directory):
            result = self.runner.execute(self.correct())
        self.assertTrue(result["verified"])
        self.assert_report_integrity(result)
        serialized = json.dumps(result)
        self.assertNotIn(str(real_parent), serialized)
        self.assertNotIn(str(alias_parent), serialized)
        self.assertTrue(aliases)
        self.assertTrue(all(not alias.exists() for alias in aliases))
        self.assert_cleaned()

    def test_image_read_is_capped_even_when_file_grows_after_stat(self):
        limit = 64
        growing_path = self.root / "growing.png"
        growing_path.touch()
        calls = []

        class GrowingFile(BytesIO):
            def read(self, size=-1):
                calls.append(size)
                if not 0 <= size <= limit + 1:
                    raise AssertionError("Image loader attempted an unbounded read")
                return super().read(size)

        real_open = Path.open

        def open_file(path, *args, **kwargs):
            if path == growing_path:
                return GrowingFile(b"x" * (limit + 100))
            return real_open(path, *args, **kwargs)

        with patch(SERVICE + ".MAX_IMAGE_BYTES", limit), patch.object(Path, "open", open_file):
            with self.assertRaisesRegex(SurfaceCorrectError, "exceeds|limit"):
                self.runner.execute(self.payload | {"source_image": str(growing_path)})
        self.assertTrue(calls)
        self.assertTrue(all(0 <= size <= limit + 1 for size in calls))
        self.backend.assert_not_called()
        self.assert_no_outputs()


if __name__ == "__main__":
    unittest.main()
