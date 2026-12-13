import hashlib
import json
import unittest

from Zoeanimation.component_inventory import REQUIRED, inspect_components


class ComponentInventoryTests(unittest.TestCase):
    def setUp(self):
        self.model = "Wan-AI/fixture"
        self.revision = "a" * 40
        self.index = {name: ["diffusers", "Fixture", {"pretrained_model_name_or_path": self.model,
                      "revision": self.revision, "subfolder": name}] for name in REQUIRED}
        self.files = {name + "/config.json": "b" * 64 for name in REQUIRED}

    def check(self, raw=None, digest=None):
        if raw is None:
            raw = json.dumps(self.index).encode()
        return inspect_components(raw, expected_sha256=digest or hashlib.sha256(raw).hexdigest(),
                                  model_id=self.model, revision=self.revision, files=self.files)

    def test_matching_references_are_not_proof_of_loading(self):
        report = self.check()
        self.assertEqual(report["status"], "declared_references_matched")
        self.assertEqual(len(report["components"]), 6)
        self.assertFalse(report["component_dependencies_verified"])
        self.assertFalse(report["generation_ready"])

    def test_mutable_revisions(self):
        for value in (None, "main", "refs/pr/1"):
            self.index["vae"][2]["revision"] = value
            self.assertIn("unpinned_component:vae", self.check()["reasons"])

    def test_external_pinned_and_unpinned(self):
        spec = self.index["text_encoder"][2]
        spec["pretrained_model_name_or_path"] = "Other/encoder"
        self.assertIn("external_component:text_encoder", self.check()["reasons"])
        spec["revision"] = None
        self.assertIn("unpinned_component:text_encoder", self.check()["reasons"])

    def test_different_revision_and_missing_files(self):
        self.index["vae"][2]["revision"] = "c" * 40
        del self.files["scheduler/config.json"]
        self.assertIn("different_revision:vae", self.check()["reasons"])
        self.assertIn("component_files_missing:scheduler", self.check()["reasons"])

    def test_unknown_missing_and_unsafe(self):
        del self.index["tokenizer"]
        self.index["extra"] = []
        self.index["vae"][2]["subfolder"] = "../escape"
        reasons = self.check()["reasons"]
        self.assertIn("missing_component:tokenizer", reasons)
        self.assertIn("unexpected_component:extra", reasons)
        self.assertIn("unsafe_subfolder:vae", reasons)

    def test_unsupported_class_and_fields(self):
        self.index["vae"][0] = "custom_module"
        self.index["transformer"][2]["repo"] = "Other/model"
        reasons = self.check()["reasons"]
        self.assertIn("unsupported_component:vae", reasons)
        self.assertIn("unsupported_component_fields:transformer", reasons)

    def test_digest_duplicate_and_bad_json(self):
        for raw, digest in ((b'{}', "a" * 64), (b'{"vae":1,"vae":2}', None), (b'invalid', None)):
            self.assertEqual(self.check(raw, digest)["status"], "blocked")
