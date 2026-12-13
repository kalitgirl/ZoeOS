import hashlib
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from Zoeanimation.upstream_manifest import collect_manifest


class File(SimpleNamespace):
    pass


class Folder(SimpleNamespace):
    pass


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.model, self.revision = "Wan-AI/fixture", "a" * 40
        self.raw = b"fixture"
        oid = hashlib.sha1(b"blob 7\0" + self.raw).hexdigest()
        self.git = File(path="config.json", size=7, blob_id=oid, lfs=None)
        self.lfs = File(path="weights.safetensors", size=500, blob_id="b" * 40,
                        lfs=SimpleNamespace(sha256="c" * 64, size=500))
        self.api = Mock()
        self.api.model_info.return_value = SimpleNamespace(id=self.model, sha=self.revision)
        self.api.list_repo_tree.return_value = [Folder(path="folder"), self.git, self.lfs]
        self.factory = Mock(return_value=self.api)
        self.patch = patch.dict(sys.modules, {"huggingface_hub": SimpleNamespace(
            HfApi=self.factory, RepoFile=File, RepoFolder=Folder)})
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def collect(self, **kwargs):
        return collect_manifest(self.model, self.revision, **kwargs)

    def test_metadata_only_is_incomplete(self):
        report = self.collect()
        self.assertFalse(report["complete"])
        self.assertEqual(report["files"], {self.lfs.path: "c" * 64})
        self.assertIn(self.git.path, report["unresolved"])
        self.factory.assert_called_once_with(endpoint="https://huggingface.co", token=False)
        self.api.list_repo_tree.assert_called_once_with(self.model, revision=self.revision, recursive=True, token=False)

    def test_git_bytes_complete_tree(self):
        report = self.collect(read_git_file=lambda path: self.raw)
        self.assertTrue(report["complete"])
        self.assertEqual(report["files"][self.git.path], hashlib.sha256(self.raw).hexdigest())
        self.assertFalse(report["component_dependencies_verified"])
        self.assertFalse(report["generation_ready"])

    def test_git_mismatch(self):
        report = self.collect(read_git_file=lambda path: b"changed")
        self.assertFalse(report["complete"])
        self.assertEqual(report["unresolved"][self.git.path], "git_bytes_unverified")

    def test_bad_lfs_not_replaced_with_blob_id(self):
        self.lfs.lfs.sha256 = "d" * 40
        report = self.collect(read_git_file=lambda path: self.raw)
        self.assertFalse(report["complete"])
        self.assertNotIn(self.lfs.path, report["files"])

    def test_revision_mismatch(self):
        self.api.model_info.return_value.sha = "b" * 40
        with self.assertRaises(ValueError):
            self.collect()
        self.api.list_repo_tree.assert_not_called()

    def test_duplicate_and_path_escape(self):
        for rows in ([self.git, self.git], [File(path="../escape", size=1, lfs=None)]):
            self.api.list_repo_tree.return_value = rows
            with self.assertRaises(ValueError):
                self.collect()

    def test_empty_tree(self):
        self.api.list_repo_tree.return_value = []
        self.assertFalse(self.collect()["complete"])
