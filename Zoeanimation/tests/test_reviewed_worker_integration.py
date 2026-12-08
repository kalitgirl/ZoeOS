"""Real worker/guard/executor integration with a synthetic, weight-free runtime."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Event, Thread
from time import monotonic, sleep
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from Zoeanimation import isolated_worker as worker
from Zoeanimation.job_journal import run_recoverable
from Zoeanimation.job_progress import ProgressWriter, STAGES, inspect_progress
from Zoeanimation.adapters.wan_animate_2.request import WanAnimate2Request, MODEL_IDS
from Zoeanimation.checkpoint_selection import CheckpointSelection
from Zoeanimation.component_inventory import REQUIRED
from Zoeanimation.external_components import resolve_component_dependencies
from Zoeanimation.reviewed_component_loader import ComponentReview


def fixture_child(work, staged, video, marker, mode):
    class Pipeline:
        def load_components(self, **kwargs):
            assert kwargs["local_files_only"] is True
            name, = kwargs["names"]
            assert Path(kwargs["pretrained_model_name_or_path"]).is_dir()
            assert kwargs["subfolder"] == name
            if name == "text_encoder":
                assert "models--Other--encoder" in kwargs["pretrained_model_name_or_path"]
                marker.write_text("active")
                if mode == "fail":
                    raise RuntimeError("simulated partial load")
                if mode == "observe":
                    deadline = monotonic() + 10
                    while not marker.with_suffix(".release").exists():
                        if monotonic() >= deadline:
                            raise RuntimeError("monitor did not release fixture")
                        sleep(.02)
                if mode == "wait":
                    while True:
                        with marker.open("a") as stream:
                            stream.write("x")
                        sleep(.02)
            cls = type("Fixture", (), {"__module__": "diffusers.fixture"})
            setattr(self, name, cls())

        def to(self, device):
            assert device == "cpu"

        def __call__(self, **kwargs):
            assert set(vars(self)) == REQUIRED
            return SimpleNamespace(videos=[["fixture"]])

    def factory(source, **kwargs):
        assert Path(source).is_dir() and kwargs["local_files_only"] is True
        return Pipeline()

    runtime = {"torch": SimpleNamespace(float32="fp32", float16="fp16"),
               "diffusers": SimpleNamespace(ModularPipeline=SimpleNamespace(from_pretrained=factory)),
               "diffusers.utils": SimpleNamespace(load_image=lambda path: None,
                   load_video=lambda *a, **kw: ([], 24),
                   export_to_video=lambda frames, path, fps: shutil.copyfile(video, path))}
    original_mark = ProgressWriter.mark
    def trace_mark(writer, stage):
        original_mark(writer, stage)
        with marker.with_suffix(".stages").open("a") as stream:
            stream.write(stage + "\n")
    with patch.dict(sys.modules, runtime), patch("importlib.metadata.version", return_value="fixture"), patch.object(ProgressWriter, "mark", trace_mark):
        worker._child(work, staged)


@unittest.skipUnless(os.name == "posix" and shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "POSIX and FFmpeg tools required")
class ReviewedWorkerIntegrationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        image, self.video = self.root / "ref.png", self.root / "drive.mp4"
        image.write_bytes(b"fixture image")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:r=24",
                        "-frames:v", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.video)],
                       check=True, timeout=15)
        self.request = WanAnimate2Request(image, self.video, "fixture", width=64, height=64,
                                           segment_frame_length=5)
        self.output = self.root / "result.mp4"
        self.marker = self.root / "marker"
        model, rev = MODEL_IDS["distilled"], "a"*40
        other, other_rev = "Other/encoder", "b"*40
        index = {n: ["diffusers", "Fixture", {"pretrained_model_name_or_path": other if n == "text_encoder" else model,
                    "revision": other_rev if n == "text_encoder" else rev, "subfolder": n}] for n in REQUIRED}
        files = {n + "/config.json": b"fixture" for n in REQUIRED if n != "text_encoder"}
        files["modular_model_index.json"] = json.dumps(index).encode()
        self.primary = self.snapshot(model, rev, files)
        self.external = {"text_encoder": self.snapshot(other, other_rev, {"text_encoder/config.json": b"external"})}
        lock = resolve_component_dependencies(self.primary, self.external)["lock_sha256"]
        self.review = ComponentReview(lock, "fixture", "fixture", REQUIRED, True, True)

    def snapshot(self, model, rev, files):
        folder = self.root / ("models--" + model.replace("/", "--")) / "snapshots" / rev
        expected = {}
        for name, raw in files.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            expected[name] = hashlib.sha256(raw).hexdigest()
        raw = json.dumps({"schema_version": 1, "model_id": model, "revision": rev,
                          "complete": True, "files": expected}).encode()
        manifest = self.root / (rev + ".json")
        manifest.write_bytes(raw)
        return CheckpointSelection(str(self.root), model, rev, str(manifest), hashlib.sha256(raw).hexdigest())

    def run_job(self, mode, *, journal_id=None, **kwargs):
        real_popen = subprocess.Popen
        processes = []
        def spawn(command, **options):
            separator = command.index("--")
            proc = real_popen(command[:separator+1] + [
                sys.executable, "-m", "Zoeanimation.tests.test_reviewed_worker_integration",
                "--fixture", *command[-2:], str(self.video), str(self.marker), mode], **options)
            processes.append(proc)
            return proc
        with patch.object(worker.subprocess, "Popen", side_effect=spawn):
            runner = worker.run_isolated if journal_id is None else run_recoverable
            journal_args = {} if journal_id is None else {"journal_root": self.root, "job_id": journal_id}
            report = runner(self.request, self.output, confirm_model_load=True,
                checkpoint=self.primary, external_components=self.external,
                component_review=self.review, timeout=20, **journal_args, **kwargs)
        self.assertTrue(processes and all(p.poll() is not None for p in processes))
        self.assertEqual(list(self.root.glob(".zoe-animation-*")), [])
        return report

    def test_success(self):
        report = self.run_job("success")
        self.assertEqual(report["status"], "completed")
        telemetry = report["telemetry"]
        self.assertEqual(telemetry["execution_identity"]["decoded_frames"], 5)
        self.assertEqual(telemetry["reviewed_component_loading"]["lock_sha256"], self.review.lock_sha256)
        self.assertEqual(telemetry["artifact_sha256"], hashlib.sha256(self.output.read_bytes()).hexdigest())
        self.assertFalse(telemetry["generation_ready"])

    def test_live_stage_and_complete_trace(self):
        observed = []
        def monitor():
            deadline = monotonic() + 12
            try:
                while monotonic() < deadline:
                    if self.marker.exists():
                        snapshot = inspect_progress(self.root, "observed")
                        if snapshot["status"] == "active" and snapshot["stage"] == "model_loading":
                            observed.append(snapshot)
                            break
                    sleep(.02)
            finally:
                self.marker.with_suffix(".release").touch()
        thread = Thread(target=monitor, daemon=True)
        thread.start()
        try:
            report = self.run_job("observe", journal_id="observed")
        finally:
            thread.join(timeout=13)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(len(observed), 1)
        self.assertIsNone(observed[0]["percent"])
        self.assertIsNone(observed[0]["eta_seconds"])
        self.assertEqual(self.marker.with_suffix(".stages").read_text().splitlines(), list(STAGES))
        final = inspect_progress(self.root, "observed")
        self.assertEqual(final["status"], "completed")
        self.assertIsNone(final["stage"])
        self.assertGreater(final["total_elapsed_seconds"], 0)

    def test_partial_failure_then_fresh_retry(self):
        self.assertEqual(self.run_job("fail")["status"], "failed")
        self.assertTrue(self.marker.exists())
        self.assertFalse(self.output.exists())
        self.assertEqual(self.run_job("success")["status"], "completed")

    def test_active_loading_cancel(self):
        cancel = Event()
        def watch():
            deadline = monotonic() + 15
            while not self.marker.exists() and monotonic() < deadline:
                sleep(.02)
            cancel.set()
        thread = Thread(target=watch, daemon=True)
        thread.start()
        try:
            self.assertEqual(self.run_job("wait", cancel=cancel)["status"], "cancelled")
        finally:
            thread.join(timeout=16)
        self.assertTrue(self.marker.exists())
        before = self.marker.stat().st_size
        sleep(.2)
        self.assertEqual(self.marker.stat().st_size, before)
        self.assertFalse(self.output.exists())


if __name__ == "__main__" and sys.argv[1:2] == ["--fixture"]:
    fixture_child(*map(Path, sys.argv[2:6]), sys.argv[6])
