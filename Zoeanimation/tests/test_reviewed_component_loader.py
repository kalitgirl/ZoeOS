import tempfile
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from Zoeanimation.checkpoint_selection import CheckpointSelection
from Zoeanimation.component_inventory import REQUIRED
from Zoeanimation.reviewed_component_loader import ComponentReview, load_reviewed_components


class ReviewedLoaderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.primary = CheckpointSelection(temp.name, "Wan-AI/fixture", "a"*40, "/fixture", "b"*64)
        self.external = CheckpointSelection(temp.name, "Other/encoder", "c"*40, "/external", "d"*64)
        self.report = {"status": "declared_dependencies_resolved", "lock_sha256": "e"*64,
                       "components": [{"name": name, "subfolder": name, "class_name": "Fixture",
                                       "library": "diffusers"} for name in sorted(REQUIRED)]}
        self.review = ComponentReview("e"*64, "fixture", "fixture", REQUIRED, True, True)
        self.pipeline = SimpleNamespace()
        def load(**kwargs):
            cls = type("Fixture", (), {"__module__": "diffusers.fixture"})
            setattr(self.pipeline, kwargs["names"][0], cls())
        self.pipeline.load_components = Mock(side_effect=load)
        for name, value in (("resolve_component_dependencies", self.report),
                            ("metadata.version", "fixture")):
            p = patch("Zoeanimation.reviewed_component_loader."+name, return_value=value)
            obj = p.start()
            self.addCleanup(p.stop)
            if name == "resolve_component_dependencies":
                self.resolve = obj

    def run_loader(self, **changes):
        kwargs = dict(review=self.review, dtype="fixture", confirm_model_load=True)
        kwargs.update(changes)
        return load_reviewed_components(self.pipeline, self.primary,
                                        {"text_encoder": self.external}, **kwargs)

    def test_named_local_loads(self):
        result = self.run_loader()
        self.assertEqual(set(result["loaded_roles"]), REQUIRED)
        self.assertFalse(result["generation_ready"])
        self.assertFalse(result["licence_verified"])
        self.assertEqual(self.resolve.call_count, 2)
        calls = {c.kwargs["names"][0]: c.kwargs for c in self.pipeline.load_components.call_args_list}
        self.assertIn("models--Other--encoder", calls["text_encoder"]["pretrained_model_name_or_path"])
        for name, args in calls.items():
            self.assertTrue(args["local_files_only"])
            self.assertEqual(args["subfolder"], name)
            if name in ("scheduler", "tokenizer"):
                self.assertNotIn("dtype", args)
            else:
                self.assertTrue(args["use_safetensors"])

    def test_review_gate(self):
        for review in (replace(self.review, private_uk_use_reviewed=False),
                       replace(self.review, compatibility_reviewed=False),
                       replace(self.review, approved_roles=frozenset()),
                       replace(self.review, lock_sha256="f"*64),
                       replace(self.review, diffusers_version="wrong")):
            with self.subTest(review=review), self.assertRaises(ValueError):
                self.run_loader(review=review)
        self.pipeline.load_components.assert_not_called()

    def test_consent_and_unresolved(self):
        with self.assertRaises(ValueError):
            self.run_loader(confirm_model_load=False)
        self.resolve.return_value = {"status": "needs_validation"}
        with self.assertRaises(ValueError):
            self.run_loader()
        self.pipeline.load_components.assert_not_called()

    def test_existing_component_blocks_all_loads(self):
        self.pipeline.vae = object()
        with self.assertRaises(ValueError):
            self.run_loader()
        self.pipeline.load_components.assert_not_called()

    def test_changed_lock_rejected(self):
        self.resolve.side_effect = [self.report, dict(self.report, lock_sha256="f"*64)]
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.run_loader()

    def test_wrong_component_class_rejected(self):
        self.pipeline.load_components.side_effect = lambda **kw: setattr(
            self.pipeline, kw["names"][0], object())
        with self.assertRaisesRegex(RuntimeError, "class"):
            self.run_loader()
