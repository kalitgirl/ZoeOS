import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from Zoeanimation.checkpoint_selection import CheckpointSelection
from Zoeanimation.component_inventory import REQUIRED
from Zoeanimation.external_components import resolve_component_dependencies


class ExternalComponentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.model, self.rev = "Wan-AI/fixture", "a" * 40
        self.other, self.other_rev = "Other/encoder", "b" * 40
        self.index = {name: ["diffusers", "Fixture", {
            "pretrained_model_name_or_path": self.other if name == "text_encoder" else self.model,
            "revision": self.other_rev if name == "text_encoder" else self.rev,
            "subfolder": name}] for name in REQUIRED}
        self.primary_files = {name + "/config.json": b"fixture" for name in REQUIRED if name != "text_encoder"}
        self.primary = self.write_primary()
        self.external = self.make_snapshot(self.other, self.other_rev, {"text_encoder/config.json": b"external"})

    def make_snapshot(self, model, rev, files):
        folder = self.root / ("models--" + model.replace("/", "--")) / "snapshots" / rev
        expected = {}
        for name, raw in files.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            expected[name] = hashlib.sha256(raw).hexdigest()
        raw = json.dumps({"schema_version": 1, "model_id": model, "revision": rev,
                          "complete": True, "files": expected}).encode()
        manifest = self.root / (model.replace("/", "--") + rev + ".json")
        manifest.write_bytes(raw)
        return CheckpointSelection(str(self.root), model, rev, str(manifest), hashlib.sha256(raw).hexdigest())

    def write_primary(self):
        return self.make_snapshot(self.model, self.rev, dict(self.primary_files,
            **{"modular_model_index.json": json.dumps(self.index).encode()}))

    def check(self, external):
        return resolve_component_dependencies(self.primary, external)

    def test_external_snapshot_resolution(self):
        report = self.check({"text_encoder": self.external})
        self.assertEqual(report["status"], "declared_dependencies_resolved")
        self.assertEqual(len(report["components"]), 6)
        self.assertEqual(len(report["lock_sha256"]), 64)
        self.assertFalse(report["runtime_loading_verified"])
        self.assertFalse(report["licence_verified"])
        self.assertFalse(report["generation_ready"])

    def test_missing_and_wrong_selection(self):
        for choices in ({}, {"text_encoder": replace(self.external, revision="c" * 40)}):
            self.assertIn("external_selection_required:text_encoder", self.check(choices)["reasons"])

    def test_modified_external_bytes(self):
        path = self.root / "models--Other--encoder" / "snapshots" / self.other_rev / "text_encoder/config.json"
        path.write_bytes(b"changed")
        self.assertIn("external_snapshot_unverified:text_encoder",
                      self.check({"text_encoder": self.external})["reasons"])

    def test_mutable_reference_is_not_silently_pinned(self):
        self.index["text_encoder"][2]["revision"] = "main"
        self.primary = self.write_primary()
        report = self.check({"text_encoder": self.external})
        self.assertIn("unpinned_component:text_encoder", report["reasons"])
        self.assertIsNone(report["lock_sha256"])

    def test_unnecessary_override(self):
        report = self.check({"text_encoder": self.external, "vae": self.primary})
        self.assertIn("unnecessary_override:vae", report["reasons"])
        self.assertIsNone(report["lock_sha256"])
