import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from Zoeanimation.checkpoint_selection import CheckpointSelection, resolve_checkpoint


class CheckpointSelectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.model = "Wan-AI/fixture"
        self.revision = "a" * 40
        self.snapshot = self.root / "models--Wan-AI--fixture" / "snapshots" / self.revision
        self.snapshot.mkdir(parents=True)
        self.index = self.snapshot / "modular_model_index.json"
        self.index.write_bytes(b"fixture")
        self.manifest = self.root / "manifest.json"
        self.data = {"schema_version": 1, "model_id": self.model, "revision": self.revision,
                     "complete": True, "files": {self.index.name: hashlib.sha256(b"fixture").hexdigest()}}
        self.selection = self.write_manifest(self.data)

    def write_manifest(self, data):
        raw = json.dumps(data).encode()
        self.manifest.write_bytes(raw)
        return CheckpointSelection(str(self.root), self.model, self.revision,
                                   str(self.manifest), hashlib.sha256(raw).hexdigest())

    def test_exact_snapshot_selected_not_attested(self):
        path, report = resolve_checkpoint(self.selection, self.model)
        self.assertEqual(path, self.snapshot)
        self.assertTrue(report["manifest_digest_matched"])
        self.assertTrue(report["bytes_match_expected"])
        self.assertFalse(report["official_provenance_verified"])
        self.assertFalse(report["loaded_revision_verified"])

    def test_wrong_model_and_revision(self):
        for selection, model in ((self.selection, "Other/model"),
                                 (replace(self.selection, revision="main"), self.model),
                                 (replace(self.selection, revision="b" * 40), self.model)):
            with self.assertRaises(ValueError):
                resolve_checkpoint(selection, model)

    def test_manifest_mutation_rejected(self):
        self.manifest.write_text("{}")
        with self.assertRaisesRegex(ValueError, "Manifest digest"):
            resolve_checkpoint(self.selection, self.model)

    def test_incomplete_manifest_rejected(self):
        selection = self.write_manifest(dict(self.data, complete=False))
        with self.assertRaisesRegex(ValueError, "completeness"):
            resolve_checkpoint(selection, self.model)

    def test_changed_checkpoint_rejected(self):
        self.index.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "file_digest_mismatch"):
            resolve_checkpoint(self.selection, self.model)
