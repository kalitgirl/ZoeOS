"""Verify installer byte bounds, integrity checks and atomic model publication."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from Zoeanimation.install_comfyui import download_artifact, main, validate_backend_root, write_backend_config


class ComfyUIInstallerLocationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.repo = self.root / "ZoeOS"
        self.repo.mkdir()
        self.managed = self.repo / ".zoeos_runtime" / "animation" / "backend" / "ComfyUI"

    def test_exact_managed_runtime_root_is_allowed(self):
        self.assertEqual(validate_backend_root(self.managed, repo=self.repo), self.managed)

    def test_external_backend_root_is_allowed(self):
        external = self.root / "external" / "ComfyUI"
        self.assertEqual(validate_backend_root(external, repo=self.repo), external)

    def test_other_repository_locations_are_rejected(self):
        for path in (self.repo, self.repo / "ComfyUI", self.managed.parent,
                     self.managed / "nested", self.repo / ".zoeos_runtime" / "other"):
            with self.subTest(path=path):
                with self.assertRaisesRegex(ValueError, "exactly"):
                    validate_backend_root(path, repo=self.repo)

    def test_managed_symlink_into_tracked_source_is_rejected(self):
        self.managed.parent.mkdir(parents=True)
        source = self.repo / "source"
        source.mkdir()
        self.managed.symlink_to(source, target_is_directory=True)
        with self.assertRaises(ValueError):
            validate_backend_root(self.managed, repo=self.repo)


class ComfyUIInstallerConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runtime = Path(self.temp.name)
        self.config_path = self.runtime / "backend.json"

    def test_install_refresh_preserves_app_preferences(self):
        self.config_path.write_text(json.dumps({
            "auto_start": True, "comfyui_url": "http://old:8188", "custom_preference": "keep"
        }), encoding="utf-8")
        write_backend_config(self.runtime, {"comfyui_url": "http://127.0.0.1:8188", "cpu": True})
        self.assertEqual(json.loads(self.config_path.read_text()), {
            "auto_start": True, "comfyui_url": "http://127.0.0.1:8188",
            "custom_preference": "keep", "cpu": True,
        })
        self.assertEqual(list(self.runtime.iterdir()), [self.config_path])

    def test_first_install_does_not_enable_auto_start(self):
        write_backend_config(self.runtime, {"cpu": True})
        self.assertNotIn("auto_start", json.loads(self.config_path.read_text()))

    def test_invalid_saved_config_is_preserved(self):
        self.config_path.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "JSON object"):
            write_backend_config(self.runtime, {"cpu": True})
        self.assertEqual(self.config_path.read_text(), "[]")


class ComfyUIInstallerMacTests(unittest.TestCase):
    def test_mac_cpu_install_uses_available_pypi_wheels_and_cpu_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "ZoeOS"
            upstreams = repo / "Zoeanimation" / "config" / "upstreams.json"
            upstreams.parent.mkdir(parents=True)
            upstreams.write_text(json.dumps({"upstreams": {"comfyui": {"recommended_version": "0.33.1"}}}))
            backend = root / "ComfyUI"
            python = backend / ".venv" / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.touch()
            with mock.patch("Zoeanimation.install_comfyui.REPO", repo), \
                 mock.patch("Zoeanimation.install_comfyui.sys.platform", "darwin"), \
                 mock.patch("Zoeanimation.install_comfyui.checkout", return_value="verified-commit"), \
                 mock.patch("Zoeanimation.install_comfyui.get_profile", return_value={"files": []}), \
                 mock.patch("Zoeanimation.install_comfyui.subprocess.run") as run, \
                 mock.patch("Zoeanimation.install_comfyui.progress"), \
                 mock.patch("builtins.print"):
                self.assertEqual(main(["--backend-root", str(backend), "--cpu"]), 0)
            commands = [call.args[0] for call in run.call_args_list]
            self.assertEqual(len(commands), 3)
            self.assertFalse(any("--index-url" in command for command in commands))
            config = json.loads((repo / ".zoeos_runtime" / "animation" / "backend.json").read_text())
            self.assertTrue(config["cpu"])
            self.assertIn("--cpu", config["launch_command"])


class ComfyUIInstallerDownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.write_bytes(b"verified model")
        self.models = self.root / "models"
        self.artifact = {
            "relative_path": "loras/model.safetensors", "filename": "model.safetensors",
            "size_bytes": self.source.stat().st_size,
            "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest(),
            "download_url": self.source.as_uri(),
        }

    def test_verified_download_is_reused_without_network(self):
        target = download_artifact(self.models, self.artifact)
        self.assertEqual(target.read_bytes(), self.source.read_bytes())
        self.source.unlink()
        self.assertEqual(download_artifact(self.models, self.artifact), target)

    def test_same_size_corrupted_existing_file_is_replaced(self):
        target = self.models / self.artifact["relative_path"]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"x" * self.artifact["size_bytes"])
        download_artifact(self.models, self.artifact)
        self.assertEqual(target.read_bytes(), self.source.read_bytes())

    def test_hash_mismatch_keeps_existing_file_and_removes_partial(self):
        target = self.models / self.artifact["relative_path"]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"old corrupted model")
        self.artifact["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            download_artifact(self.models, self.artifact)
        self.assertEqual(target.read_bytes(), b"old corrupted model")
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_oversized_download_is_rejected_without_publishing(self):
        self.artifact["size_bytes"] -= 1
        with self.assertRaisesRegex(ValueError, "exceeds recorded size"):
            download_artifact(self.models, self.artifact)
        self.assertEqual(list((self.models / "loras").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
