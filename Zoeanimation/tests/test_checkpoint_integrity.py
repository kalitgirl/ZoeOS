import hashlib
import tempfile
import unittest
from pathlib import Path

from Zoeanimation.checkpoint_integrity import inspect_snapshot


class CheckpointIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.revision = "a" * 40
        self.repo = self.root / "models--Wan-AI--fixture"
        self.snapshot = self.repo / "snapshots" / self.revision
        self.snapshot.mkdir(parents=True)
        self.file = self.snapshot / "model_index.json"
        self.file.write_bytes(b"fixture")
        self.expected = {self.file.name: hashlib.sha256(b"fixture").hexdigest()}

    def check(self, **overrides):
        args = dict(cache_root=self.root, model_id="Wan-AI/fixture", revision=self.revision, expected=self.expected)
        args.update(overrides)
        return inspect_snapshot(**args)

    def test_match_is_not_provenance(self):
        report = self.check()
        self.assertEqual(report["status"], "matched")
        self.assertTrue(report["bytes_match_expected"])
        self.assertEqual(report["files_checked"], 1)
        for key in ("official_provenance_verified", "loaded_revision_verified", "generation_ready", "state_modified"):
            self.assertFalse(report[key])

    def test_mutation(self):
        self.file.write_bytes(b"changed")
        self.assertEqual(self.check()["reason"], "file_digest_mismatch")

    def test_extra_and_missing(self):
        extra = self.snapshot / "unexpected.py"
        extra.touch()
        self.assertEqual(self.check()["reason"], "unexpected_snapshot_file")
        extra.unlink()
        self.file.unlink()
        self.assertEqual(self.check()["reason"], "missing_snapshot_file")

    def test_immutable_revision_and_manifest(self):
        for args in ({"revision": "main"}, {"model_id": "../fixture"}, {"expected": {}},
                     {"expected": {"../escape": "a" * 64}}, {"expected": {"x": "bad"}}):
            with self.subTest(args=args):
                self.assertEqual(self.check(**args)["status"], "blocked")

    def test_cache_blob_link(self):
        blob = self.repo / "blobs" / "fixture"
        blob.parent.mkdir()
        self.file.replace(blob)
        self.file.symlink_to(blob)
        self.assertEqual(self.check()["status"], "matched")

    def test_external_link_rejected(self):
        external = self.root / "outside"
        self.file.replace(external)
        self.file.symlink_to(external)
        self.assertEqual(self.check()["reason"], "invalid_blob_link")
