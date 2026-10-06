"""HTTP contract tests for the ComfyUI bridge; no GPU or model download needed."""
from __future__ import annotations

import base64
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from Zoeanimation.runner import AnimationRunner
from Zoeanimation.workflow import LORA_FILENAMES, REQUIRED_NODES, build_workflow

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Z0AAAAABJRU5ErkJggg==")


def inventory(dynamic=False):
    nodes = {name: {"input": {"required": {}}} for name in REQUIRED_NODES + ("LoadImage",)}
    for node, field, options in (
        ("UNETLoader", "unet_name", ["WAN/Wan2_2-I2V-A14B-HIGH_bf16.safetensors", "WAN/Wan2_2-I2V-A14B-LOW_bf16.safetensors"]),
        ("UNETLoader", "weight_dtype", ["default"]),
        ("LoraLoaderModelOnly", "lora_name", list(LORA_FILENAMES.values())),
        ("CLIPLoader", "clip_name", ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"]),
        ("CLIPLoader", "type", ["wan"]),
        ("VAELoader", "vae_name", ["wan_2.1_vae.safetensors"]),
        ("KSamplerAdvanced", "sampler_name", ["dpmpp_2m_sde"]),
        ("KSamplerAdvanced", "scheduler", ["sgm_uniform"]),
        ("SaveVideo", "format", ["mp4", "auto"]),
        ("SaveVideo", "codec", ["h264", "auto"]),
    ):
        nodes[node]["input"]["required"][field] = [options]
    if dynamic == "codec":
        nodes["SaveVideo"]["input"]["required"]["format"] = ["COMBO", {"options": ["auto", "mp4"]}]
        nodes["SaveVideo"]["input"]["required"]["codec"] = ["COMFY_DYNAMICCOMBO_V3", {
            "options": [{"key": "auto", "inputs": {}}, {"key": "h264", "inputs": {"optional": {
                "encoding": ["COMFY_DYNAMICCOMBO_V3", {"options": [{"key": "auto", "inputs": {}}]}]
            }}}]
        }]
    elif dynamic:
        nodes["SaveVideo"]["input"]["required"]["format"] = ["COMFY_DYNAMICCOMBO_V3", {
            "options": [{"key": "mp4", "inputs": {"required": {"codec": ["COMFY_DYNAMICCOMBO_V3", {
                "options": [{"key": "h264", "inputs": {}}]
            }]}}}]
        }]
        del nodes["SaveVideo"]["input"]["required"]["codec"]
    return nodes


@contextmanager
def comfy_server(video=b"", nodes=None, mode="success"):
    state = {"requests": [], "prompt": None, "uploads": [], "polls": 0,
             "nodes": inventory() if nodes is None else nodes, "video": video, "mode": mode}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, value, status=200, content_type="application/json"):
            body = value if isinstance(value, bytes) else json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            state["requests"].append(("GET", self.path))
            endpoint = urlsplit(self.path).path
            if endpoint == "/object_info":
                return self.reply(state["nodes"])
            if endpoint == "/system_stats":
                return self.reply({"devices": [{"type": "cuda", "name": "test GPU", "vram_total": 12345}]})
            if endpoint == "/history/test-prompt":
                state["polls"] += 1
                if mode == "timeout" or state["polls"] == 1:
                    return self.reply({})
                if mode == "execution_error":
                    return self.reply({"test-prompt": {"status": {"completed": False, "status_str": "error",
                                                                  "messages": [["execution_error", {"exception_message": "private traceback"}]]}}})
                file = "video.mp4" if mode != "traversal" else "../../video.mp4"
                outputs = {"15": {"images": [{"filename": file, "subfolder": "ZoeOS", "type": "output"}]}}
                if mode == "no_video":
                    outputs = {}
                return self.reply({"test-prompt": {"status": {"completed": True, "status_str": "success"}, "outputs": outputs}})
            if endpoint == "/view":
                return self.reply(state["video"], content_type="video/mp4")
            return self.reply({"error": "missing"}, 404)

        def do_POST(self):
            state["requests"].append(("POST", self.path))
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/upload/image":
                state["uploads"].append(body)
                return self.reply({"name": "uploaded.png", "subfolder": "chat", "type": "input"})
            if self.path == "/prompt":
                state["prompt"] = json.loads(body)
                if mode == "queue_error":
                    return self.reply({"error": "invalid", "node_errors": {"15": ["incompatible"]}})
                return self.reply({"prompt_id": "test-prompt", "number": 1, "node_errors": {}})
            return self.reply({}, 404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    state["url"] = f"http://127.0.0.1:{server.server_port}"
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.video_root = tempfile.TemporaryDirectory()
        cls.video = None
        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            path = Path(cls.video_root.name) / "video.mp4"
            result = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=256x256:r=16",
                                     "-frames:v", "5", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], capture_output=True, timeout=20)
            if result.returncode == 0:
                cls.video = path.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.video_root.cleanup()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.uploads = self.root / "chat_uploads"
        self.uploads.mkdir()
        self.source = self.uploads / "stored.bin"
        self.source.write_bytes(PNG)
        self.payload = {"prompt": "A blue frame moves slowly", "operation": "text_to_video", "width": 256, "height": 256,
                        "frames": 5, "fps": 16, "seed": 42}

    def tearDown(self):
        self.directory.cleanup()

    def runner(self, state, **settings):
        env = {"ZOEANIMATION_COMFYUI_URL": state["url"], "ZOEANIMATION_POLL_INTERVAL": "0.01", **settings}
        return AnimationRunner(self.root, env=env, uploads_root=self.uploads)

    def require_video(self):
        if self.video is None:
            self.skipTest("FFmpeg H.264 encoder and ffprobe are required for the real MP4 fixture")

    def test_unconfigured_is_truthful(self):
        runner = AnimationRunner(self.root, env={})
        self.assertEqual(runner.health()["status"], "unconfigured")
        self.assertFalse(runner.health()["generation_ready"])
        self.assertFalse(runner.execute(self.payload)["ok"])

    def test_unreachable_and_bad_configuration_are_structured(self):
        for url, expected in [("ftp://example.com", "configuration_error"), ("http://[bad-ipv6", "configuration_error"),
                              ("http://127.0.0.1:1", "backend_unavailable")]:
            with self.subTest(url=url):
                runner = AnimationRunner(self.root, env={"ZOEANIMATION_COMFYUI_URL": url})
                self.assertEqual(runner.health()["error"], expected)

    def test_health_checks_inventory_without_queueing(self):
        with comfy_server() as state:
            health = self.runner(state).health()
            self.assertTrue(health["ok"])
            self.assertFalse(health["render_verified"])
            self.assertEqual(set(health["tasks"]), {"text_to_video", "image_to_video"})
            self.assertEqual(len(health["models"]), 6)
            self.assertIsNone(state["prompt"])

    def test_missing_models_nodes_encoder_and_validator(self):
        nodes = inventory()
        del nodes["SaveVideo"]
        nodes["LoraLoaderModelOnly"]["input"]["required"]["lora_name"] = [[LORA_FILENAMES["high_lora"]]]
        nodes["CLIPLoader"]["input"]["required"]["clip_name"] = [["t5_small.safetensors"]]
        with comfy_server(nodes=nodes) as state, patch("Zoeanimation.runner.shutil.which", return_value=None):
            health = self.runner(state).health()
            self.assertFalse(health["ok"])
            self.assertIn("SaveVideo", " ".join(health["blockers"]))
            self.assertNotIn("low_lora", health["models"])
            self.assertNotIn("text_encoder", health["models"])
            self.assertIn("ffprobe", " ".join(health["blockers"]))
            self.assertFalse(self.runner(state).execute(self.payload)["ok"])
            self.assertIsNone(state["prompt"])

    def test_ambiguous_models_require_explicit_choice(self):
        nodes = inventory()
        extra = "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors"
        nodes["UNETLoader"]["input"]["required"]["unet_name"][0].append(extra)
        with comfy_server(nodes=nodes) as state:
            self.assertFalse(self.runner(state).health()["ok"])
            self.assertTrue(self.runner(state, ZOEANIMATION_COMFYUI_HIGH_MODEL=extra).health()["ok"])
            self.assertFalse(self.runner(state, ZOEANIMATION_COMFYUI_HIGH_MODEL="absent.safetensors").health()["ok"])

    def test_rejects_incompatible_model_family_even_when_configured(self):
        nodes = inventory()
        incompatible = "wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors"
        nodes["UNETLoader"]["input"]["required"]["unet_name"][0].append(incompatible)
        with comfy_server(nodes=nodes) as state:
            self.assertFalse(self.runner(state, ZOEANIMATION_COMFYUI_HIGH_MODEL=incompatible).health()["ok"])

    def test_native_dynamic_savevideo_inputs(self):
        with comfy_server(nodes=inventory(dynamic=True)) as state:
            runner = self.runner(state)
            health = runner.health()
            self.assertTrue(health["ok"])
            graph = build_workflow(runner._normalize(self.payload), health["models"], state["nodes"], "ZoeOS/example")
            self.assertEqual(graph["15"]["inputs"]["format.codec"], "h264")
            self.assertNotIn("codec", graph["15"]["inputs"])

    def test_v0331_native_dynamic_codec_savevideo_inputs(self):
        with comfy_server(nodes=inventory(dynamic="codec")) as state:
            runner = self.runner(state)
            health = runner.health()
            self.assertTrue(health["ok"], health)
            graph = build_workflow(runner._normalize(self.payload), health["models"], state["nodes"], "ZoeOS/example")
            self.assertEqual(graph["15"]["inputs"]["codec"], "h264")
            self.assertNotIn("format.codec", graph["15"]["inputs"])

    def test_executes_real_http_contract_and_validates_mp4(self):
        self.require_video()
        with comfy_server(video=self.video) as state:
            runner = self.runner(state)
            result = runner.execute(self.payload)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["status"], "completed")
            artifact = runner.artifact_path(result["artifact_id"])
            self.assertIsNotNone(artifact)
            self.assertEqual(artifact.read_bytes(), self.video)
            self.assertTrue(result["provenance"]["render_verified"])
            self.assertEqual(result["provenance"]["video_validation"]["codec"], "h264")
            graph = state["prompt"]["prompt"]
            high, low = graph["10"]["inputs"], graph["11"]["inputs"]
            self.assertEqual((high["steps"], high["start_at_step"], high["end_at_step"], high["cfg"]), (4, 0, 2, 1.0))
            self.assertEqual((low["steps"], low["start_at_step"], low["end_at_step"], low["add_noise"]), (4, 2, 4, "disable"))
            self.assertEqual(low["latent_image"], ["10", 0])
            self.assertEqual(graph["3"]["inputs"]["lora_name"], LORA_FILENAMES["high_lora"])
            self.assertEqual(graph["4"]["inputs"]["lora_name"], LORA_FILENAMES["low_lora"])
            self.assertNotIn("14", graph)

    def test_uploads_attached_image_then_conditions_wan(self):
        self.require_video()
        with comfy_server(video=self.video) as state:
            runner = self.runner(state)
            payload = self.payload | {"operation": "image_to_video", "source_image": {"path": str(self.source), "attachment_id": "chat-test"}}
            result = runner.execute(payload)
            self.assertTrue(result["ok"], result)
            self.assertIn(PNG, state["uploads"][0])
            self.assertIn(b'.png"', state["uploads"][0])
            graph = state["prompt"]["prompt"]
            self.assertEqual(graph["14"]["inputs"]["image"], "chat/uploaded.png")
            self.assertEqual(graph["9"]["inputs"]["start_image"], ["14", 0])
            self.assertEqual(result["provenance"]["source_image"]["attachment_id"], "chat-test")

    def test_rejects_source_outside_upload_store_and_symlinks(self):
        outside = self.root / "private.png"
        outside.write_bytes(PNG)
        symlink = self.uploads / "alias.bin"
        symlink.symlink_to(outside)
        with comfy_server() as state:
            for source in (str(outside), str(symlink), "/etc/passwd"):
                result = self.runner(state).execute(self.payload | {"operation": "image_to_video", "source_image": {"path": source}})
                self.assertEqual(result["error"], "invalid_source")
            self.assertEqual(state["requests"], [])

    def test_invalid_image_and_request_never_queue(self):
        self.source.write_text("not an image")
        with comfy_server() as state:
            for fields in ({"width": 257}, {"frames": 8}, {"fps": float("nan")}, {"seed": -1}, {"prompt": ""},
                           {"operation": "image_to_video", "source_image": {"path": str(self.source)}}):
                result = self.runner(state).execute(self.payload | fields)
                self.assertFalse(result["ok"])
            self.assertEqual(state["requests"], [])

    def test_execution_and_queue_errors_do_not_register_artifacts(self):
        for mode, error in (("execution_error", "execution_failed"), ("queue_error", "queue_rejected"),
                            ("no_video", "invalid_artifact"), ("traversal", "invalid_artifact")):
            with self.subTest(mode=mode), comfy_server(mode=mode) as state:
                result = self.runner(state).execute(self.payload)
                self.assertFalse(result["ok"])
                self.assertEqual(result["error"], error)
                self.assertNotIn("private traceback", result["message"])
                self.assertFalse((self.root / "animation" / "artifacts").exists())

    def test_timeout_retains_prompt_id_without_cancelling_shared_queue(self):
        with comfy_server(mode="timeout") as state:
            result = self.runner(state, ZOEANIMATION_JOB_TIMEOUT="0.04").execute(self.payload)
            self.assertFalse(result["ok"])
            self.assertEqual(result["status"], "pending")
            self.assertEqual(result["prompt_id"], "test-prompt")
            self.assertEqual(result["error"], "job_timeout")
            self.assertFalse(any("interrupt" in path for _, path in state["requests"]))

    def test_spoofed_truncated_and_wrong_dimension_artifacts_are_rejected(self):
        for data in (b"<html>bad output</html>", b"\x00\x00\x00\x18ftypisom" + b"\x00" * 30):
            with self.subTest(data=data), comfy_server(video=data) as state:
                result = self.runner(state).execute(self.payload)
                self.assertEqual(result["error"], "invalid_artifact")
                self.assertEqual(list((self.root / "animation" / "artifacts").glob("*")), [])
        self.require_video()
        with comfy_server(video=self.video) as state:
            result = self.runner(state).execute(self.payload | {"width": 512})
            self.assertEqual(result["error"], "invalid_artifact")

    def test_artifact_lookup_rejects_unregistered_modified_and_traversal_ids(self):
        runner = AnimationRunner(self.root, env={})
        self.assertIsNone(runner.artifact_path("../../private"))
        self.assertIsNone(runner.artifact_path("a" * 32))
        self.require_video()
        with comfy_server(video=self.video) as state:
            runner = self.runner(state)
            result = runner.execute(self.payload)
            self.assertTrue(result["ok"], result)
            Path(result["artifact_path"]).write_bytes(b"modified")
            self.assertIsNone(runner.artifact_path(result["artifact_id"]))


if __name__ == "__main__":
    unittest.main()
