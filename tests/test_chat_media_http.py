"""Exercise attachment and animation HTTP routes through the real owner gate."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import copy
import http.client
from http.server import ThreadingHTTPServer
import inspect
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from Zoeanimation.runner import AnimationRunner
from zoeos_integration.chat_upload_store import ChatUploadStore
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession
from zoeos_integration.cognitive_transport import CognitiveReply, CognitiveTransport
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry, SkillSpec
from zoeos_integration.zoecode_host import OwnerSessionGate
from zoeos_ui.runtime import ZoeVisualRuntime
from zoeos_ui import server


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j2ioAAAAASUVORK5CYII=")


class CapturingTransport(CognitiveTransport):
    name = "http_test_capture"

    def __init__(self):
        self.calls = []

    @property
    def configured(self):
        return True

    def generate(self, messages, *, instructions):
        self.calls.append({"messages": copy.deepcopy(list(messages)), "instructions": instructions})
        return CognitiveReply(True, "The supplied attachment context is available.", provider=self.name)


class FakeAnimation:
    """Deterministic boundary stub; never calls a GPU or external service."""

    def __init__(self, root):
        self.calls = []
        self.ready = True
        self.video = root / "render.mp4"
        self.video.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42")
        self.result = {"ok": True, "artifact_id": "test-render", "artifact_path": str(self.video),
                       "message": "The execution boundary accepted the test render."}

    def health(self):
        return {"ok": self.ready, "generation_ready": self.ready}

    def execute(self, payload):
        self.calls.append(copy.deepcopy(payload))
        return dict(self.result)

    def artifact_path(self, artifact_id):
        return self.video if artifact_id == "test-render" else None


class ChatMediaHTTPTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.uploads = ChatUploadStore(self.root / "uploads")
        self.transport = CapturingTransport()
        self.animation = FakeAnimation(self.root)
        permissions = frozenset({"files.read", "models.use", "workspace.write"})
        registry = SkillRegistry([SkillSpec("animation", "Zoe Animation", "Animation", "Render video",
                                          metadata={"permissions": list(permissions)})])
        self.orchestrator = ZoeOrchestrator(registry, ConnectivityState(False))
        session_options = {}
        if "attachment_resolver" in inspect.signature(ZoeCognitiveSession).parameters:
            session_options["attachment_resolver"] = self.uploads.resolve
        self.session = ZoeCognitiveSession(
            registry, self.orchestrator, transport=self.transport,
            bindings={"animation": SkillBinding(
                executor=server._animation_execute,
                permissions=permissions,
                health=lambda: bool(server.ANIMATION.health().get("generation_ready")),
                payload_builder=server._animation_payload,
                attachment_payload_builder=server._animation_payload,
            )},
            **session_options,
        )
        self.runtime = ZoeVisualRuntime(cognitive_session=self.session)
        self.gate = OwnerSessionGate(token="local-http-test-owner-session")
        globals_patch = patch.multiple(server, CHAT_UPLOADS=self.uploads, RUNTIME=self.runtime,
                                       COGNITIVE=self.session, ORCHESTRATOR=self.orchestrator,
                                       ANIMATION=self.animation, OWNER_SESSION=self.gate,
                                       EXECUTION_LEDGER=None)
        globals_patch.start()
        self.addCleanup(globals_patch.stop)
        logging_patch = patch.object(server.ZoeHandler, "log_message", lambda *args: None)
        logging_patch.start()
        self.addCleanup(logging_patch.stop)
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), server.ZoeHandler)
        self.http.daemon_threads = True
        self.thread = threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join(timeout=3)

    def request(self, method, target, body=None, *, authorized=True, headers=None):
        outgoing = dict(headers or {})
        if authorized:
            outgoing["X-ZoeOS-Owner-Token"] = self.gate.token
        if isinstance(body, dict):
            body = json.dumps(body).encode()
            outgoing.setdefault("Content-Type", "application/json")
        connection = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            connection.request(method, target, body, outgoing)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def json_request(self, method, target, body=None, **kwargs):
        status, headers, raw = self.request(method, target, body, **kwargs)
        return status, headers, json.loads(raw)

    def upload(self, content=PNG, filename="photo.png", content_type="application/octet-stream"):
        target = "/api/chat/attachments?" + urlencode({"filename": filename})
        status, _, payload = self.json_request("POST", target, content, headers={"Content-Type": content_type})
        self.assertEqual(status, 201)
        self.assertTrue(payload["ok"])
        self.assertNotIn("path", payload["attachment"])
        return payload["attachment"]

    def assert_no_model_or_executor_calls(self):
        self.assertEqual(self.transport.calls, [])
        self.assertEqual(self.animation.calls, [])

    def test_owner_gate_blocks_upload_retrieval_attached_chat_and_animation(self):
        item = self.upload()
        cases = [
            ("POST", "/api/chat/attachments?filename=image.png", PNG),
            ("GET", item["url"], None),
            ("POST", "/api/chat", {"message": "Review it", "attachment_ids": [item["attachment_id"]]}),
            ("POST", "/api/chat", {"message": "/skill animation ocean"}),
            ("POST", "/api/chat/attachments/remove", {"attachment_id": item["attachment_id"]}),
            ("POST", "/api/animation/generate", {"prompt": "A drifting cloud", "attachment_ids": [item["attachment_id"]]}),
            ("GET", "/api/animation/health", None),
            ("GET", "/api/animation/artifact?artifact_id=test-render", None),
        ]
        for method, target, body in cases:
            with self.subTest(method=method, target=target):
                status, _, result = self.json_request(method, target, body, authorized=False)
                self.assertEqual(status, 401)
                self.assertEqual(result["error"], "owner_session_required")
        self.assert_no_model_or_executor_calls()
        self.assertEqual(len(list(self.uploads.root.iterdir())), 2)

    def test_valid_token_cannot_bypass_origin_or_host_gate(self):
        for headers in ({"Origin": "https://example.invalid"}, {"Host": "example.invalid"}):
            with self.subTest(headers=headers):
                status, _, result = self.json_request("POST", "/api/chat/attachments?filename=image.png", PNG, headers=headers)
                self.assertEqual(status, 401)
                self.assertEqual(result["error"], "owner_session_required")
        self.assertEqual(list(self.uploads.root.iterdir()), [])

    def test_binary_image_and_document_reach_real_model_content(self):
        image = self.upload(content_type="text/html")
        document = self.upload(b"The project launch date is October 21.", "notes.md", "image/png")
        self.assertEqual(image["media_type"], "image/png")
        status, _, result = self.json_request("POST", "/api/chat", {
            "message": "Describe the picture and review the notes.",
            "attachment_ids": [image["attachment_id"], document["attachment_id"]],
        })
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(len(self.transport.calls), 1)
        content = self.transport.calls[0]["messages"][-1]["content"]
        pixel_part = next(part for part in content if part["type"] == "input_image")
        self.assertEqual(base64.b64decode(pixel_part["image_url"].split(",", 1)[1]), PNG)
        self.assertTrue(any("October 21" in part.get("text", "") for part in content))
        self.assertEqual([item["context_mode"] for item in result["metadata"]["attachments"]], ["image", "extracted_text"])
        self.assertNotIn(str(self.root), json.dumps(result))
        self.assertNotIn(str(self.root), json.dumps(self.runtime.snapshot()["messages"]))
        self.assertTrue(all("path" not in item for message in self.runtime.snapshot()["messages"] for item in message["attachments"]))

    def test_file_only_message_gets_default_prompt_but_empty_chat_is_rejected(self):
        document = self.upload(b"Quarterly revenue: 42.", "report.txt")
        status, _, result = self.json_request("POST", "/api/chat", {"message": "  ", "attachment_ids": [document["attachment_id"]]})
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        content = self.transport.calls[0]["messages"][-1]["content"]
        self.assertEqual(content[0]["text"], "Describe the attached files.")
        self.assertTrue(any("Quarterly revenue" in part.get("text", "") for part in content))
        status, _, result = self.json_request("POST", "/api/chat", {"message": ""})
        self.assertEqual(status, 400)
        self.assertEqual(result["error"], "empty_message")
        self.assertEqual(len(self.transport.calls), 1)

    def test_video_upload_without_decoder_has_truthful_model_limitation(self):
        clip = b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42"
        item = self.upload(clip, "clip.mp4", "image/png")
        self.assertEqual(item["kind"], "video")
        self.assertEqual(item["media_type"], "video/mp4")
        with patch("zoeos_integration.chat_context.shutil.which", return_value=None):
            status, _, result = self.json_request("POST", "/api/chat", {"message": "Describe the video", "attachment_ids": [item["attachment_id"]]})
        self.assertEqual(status, 200)
        receipt = result["metadata"]["attachments"][0]
        self.assertEqual(receipt["context_mode"], "metadata_only")
        self.assertIn("requires ffmpeg", receipt["limitation"])
        content = self.transport.calls[0]["messages"][-1]["content"]
        self.assertFalse(any(part["type"] == "input_image" for part in content))
        status, headers, body = self.request("GET", item["url"], headers={"Range": "bytes=0-11"})
        self.assertEqual((status, body), (206, clip[:12]))
        self.assertEqual(headers["Content-Type"], "video/mp4")

    def test_http_turn_attachment_count_and_bytes_limits_precede_model_calls(self):
        items = [self.upload() for _ in range(9)]
        ids = [item["attachment_id"] for item in items]
        for target, payload in (("/api/chat", {"message": "Describe these", "attachment_ids": ids}),
                                ("/api/animation/generate", {"prompt": "Ocean", "attachment_ids": ids})):
            with self.subTest(target=target):
                status, _, result = self.json_request("POST", target, payload)
                self.assertEqual(status, 400)
                self.assertEqual(result["error"], "too_many_attachments")
        self.uploads.max_turn_bytes = len(PNG)
        status, _, result = self.json_request("POST", "/api/chat", {"message": "Describe these", "attachment_ids": ids[:2]})
        self.assertEqual(status, 400)
        self.assertEqual(result["error"], "attachments_too_large")
        self.assert_no_model_or_executor_calls()

    def test_binary_upload_larger_than_json_limit_is_streamed_and_bounded(self):
        data = b"Upload context\n" + b"x" * 1_000_100
        item = self.upload(data, "long.txt", "text/plain")
        self.assertEqual(item["size_bytes"], len(data))
        self.assertEqual(Path(self.uploads.get(item["attachment_id"])["path"]).read_bytes(), data)
        status, _, result = self.json_request("POST", "/api/chat", {"message": "Read this", "attachment_ids": [item["attachment_id"]]})
        self.assertEqual(status, 200)
        self.assertTrue(result["metadata"]["attachments"][0]["truncated"])
        content = self.transport.calls[0]["messages"][-1]["content"]
        self.assertLess(len(json.dumps(content)), 20000)

    def test_retrieval_supports_private_ranges_and_safe_document_disposition(self):
        image = self.upload()
        status, headers, body = self.request("GET", image["url"])
        self.assertEqual((status, body), (200, PNG))
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertTrue(headers["Content-Disposition"].startswith("inline;"))
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Cache-Control"], "no-store")
        status, headers, body = self.request("GET", image["url"], headers={"Range": "bytes=1-5"})
        self.assertEqual((status, body), (206, PNG[1:6]))
        self.assertEqual(headers["Content-Range"], f"bytes 1-5/{len(PNG)}")
        status, _, body = self.request("GET", image["url"], headers={"Range": "bytes=-4"})
        self.assertEqual((status, body), (206, PNG[-4:]))
        status, headers, body = self.request("GET", image["url"], headers={"Range": "bytes=9999-"})
        self.assertEqual((status, body), (416, b""))
        self.assertEqual(headers["Content-Range"], f"bytes */{len(PNG)}")
        document = self.upload(b"body", "report.txt", "text/plain")
        status, headers, body = self.request("GET", document["url"])
        self.assertEqual((status, body), (200, b"body"))
        self.assertTrue(headers["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(headers["Content-Security-Policy"], "sandbox; default-src 'none'")

    def test_browser_active_content_is_never_served_as_inline_media(self):
        content = b"<svg onload=\"alert('hello')\"></svg>"
        item = self.upload(content, 'C:\\private\\quoted"\r\nheader.svg', "image/svg+xml")
        status, headers, body = self.request("GET", item["url"])
        self.assertEqual((status, body), (200, content))
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertTrue(headers["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("\r", headers["Content-Disposition"])
        self.assertNotIn("\n", headers["Content-Disposition"])

    def test_short_and_oversized_uploads_publish_nothing(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            connection.request("POST", "/api/chat/attachments?filename=partial.txt", b"part",
                               {"Content-Length": "5", "X-ZoeOS-Owner-Token": self.gate.token})
            connection.sock.shutdown(socket.SHUT_WR)
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            self.assertEqual(json.loads(response.read())["error"], "attachment_incomplete")
        finally:
            connection.close()
        status, _, result = self.json_request("POST", "/api/chat/attachments?filename=too-large.dat", b"x",
                                             headers={"Content-Length": str(self.uploads.max_bytes + 1)})
        self.assertEqual(status, 413)
        self.assertEqual(result["error"], "attachment_too_large")
        self.assertEqual(list(self.uploads.root.iterdir()), [])
        self.assert_no_model_or_executor_calls()

    def test_unknown_traversal_and_nonlist_ids_never_reach_models(self):
        invalid_ids = [["chat_" + "f" * 32], ["../secrets/private.txt"], [str(self.root / "outside.txt")],
                       [{"path": str(self.root / "outside.txt")}], "chat_" + "f" * 32, None]
        for ids in invalid_ids:
            for target, payload in (("/api/chat", {"message": "Review this", "attachment_ids": ids}),
                                    ("/api/animation/generate", {"prompt": "Render this", "attachment_ids": ids})):
                with self.subTest(ids=ids, target=target):
                    status, _, result = self.json_request("POST", target, payload)
                    self.assertEqual(status, 400)
                    self.assertFalse(result["ok"])
        status, _, result = self.json_request("GET", "/api/chat/attachments?" + urlencode({"attachment_id": "../private.txt"}))
        self.assertEqual(status, 404)
        self.assertFalse(result["ok"])
        self.assert_no_model_or_executor_calls()

    def test_tampered_upload_is_unavailable_for_chat_download_and_generation(self):
        item = self.upload()
        path = Path(self.uploads.get(item["attachment_id"])["path"])
        path.write_bytes(b"x" * len(PNG))
        status, _, result = self.json_request("GET", item["url"])
        self.assertEqual(status, 404)
        for target, payload in (("/api/chat", {"message": "Review it", "attachment_ids": [item["attachment_id"]]}),
                                ("/api/animation/generate", {"prompt": "Ocean", "attachment_ids": [item["attachment_id"]]})):
            with self.subTest(target=target):
                status, _, result = self.json_request("POST", target, payload)
                self.assertEqual(status, 400)
                self.assertEqual(result["error"], "attachment_integrity_mismatch")
        self.assert_no_model_or_executor_calls()

    def test_browser_paths_and_claimed_receipts_cannot_override_trusted_source(self):
        item = self.upload()
        outside = self.root / "outside.txt"
        outside.write_text("Secret outside staged upload")
        status, _, result = self.json_request("POST", "/api/animation/generate", {
            "prompt": "Camera pans across the water", "attachment_ids": [item["attachment_id"]],
            "source_image": {"path": str(outside), "category": "image"},
            "artifact_path": str(outside), "execution_receipt": {"status": "succeeded", "artifact_id": "forged"},
        })
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(result["execution_receipt"]["status"], "succeeded")
        self.assertEqual(result["execution_receipt"]["result_summary"]["artifact_id"], "test-render")
        source = self.animation.calls[0]["source_image"]
        self.assertEqual(source["attachment_id"], item["attachment_id"])
        self.assertEqual(Path(source["path"]).read_bytes(), PNG)
        self.assertEqual(Path(source["path"]).parent, self.uploads.root)
        self.assertNotIn(str(outside), json.dumps(self.animation.calls))
        self.assertNotIn(str(self.root), json.dumps(result))
        self.assertEqual(self.transport.calls, [])

    def test_raw_browser_attachment_paths_are_not_read_by_chat(self):
        outside = self.root / "outside.txt"
        outside.write_text("Secret outside staged upload")
        status, _, result = self.json_request("POST", "/api/chat", {
            "message": "Review the uploaded information", "attachments": [{"path": str(outside), "filename": "outside.txt", "media_type": "text/plain"}],
        })
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        captured = json.dumps(self.transport.calls)
        self.assertNotIn("Secret outside staged upload", captured)
        self.assertNotIn(str(outside), captured)
        self.assertEqual(self.animation.calls, [])

    def test_chat_animation_resolves_real_source_and_returns_private_video_url(self):
        item = self.upload()
        status, _, result = self.json_request("POST", "/api/chat", {"message": "/skill animation make the water ripple", "attachment_ids": [item["attachment_id"]]})
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        receipt = result["execution_receipt"]
        self.assertEqual(receipt["status"], "succeeded")
        self.assertEqual(receipt["result_summary"]["video_url"], "/api/animation/artifact?artifact_id=test-render")
        self.assertEqual(self.animation.calls[0]["operation"], "image_to_video")
        self.assertEqual(Path(self.animation.calls[0]["source_image"]["path"]).read_bytes(), PNG)
        self.assertEqual(result["metadata"]["attachments"][0]["context_mode"], "submitted_to_skill")
        self.assertNotIn(str(self.root), json.dumps(result))
        status, headers, body = self.request("GET", receipt["result_summary"]["video_url"])
        self.assertEqual((status, body), (200, self.animation.video.read_bytes()))
        self.assertEqual(headers["Content-Type"], "video/mp4")

    def test_executor_ok_false_cannot_be_reported_as_success(self):
        self.animation.result = {"ok": False, "error": "backend_render_failed", "message": "Backend did not render the video.",
                                 "artifact_id": "forged-success", "video_url": "/forged.mp4"}
        for target, payload, expected_status in (
            ("/api/chat", {"message": "/skill animation moving clouds"}, 200),
            ("/api/animation/generate", {"prompt": "moving clouds"}, 503),
        ):
            with self.subTest(target=target):
                status, _, result = self.json_request("POST", target, payload)
                self.assertEqual(status, expected_status)
                self.assertFalse(result["ok"])
                receipt = result["execution_receipt"]
                self.assertEqual(receipt["status"], "failed")
                self.assertFalse(receipt["succeeded"])
                self.assertEqual(receipt["result_summary"]["error"], "backend_render_failed")
                self.assertEqual(receipt["result_summary"]["message"], "Backend did not render the video.")
                self.assertNotIn("forged-success", json.dumps(result))
        self.assertEqual(self.transport.calls, [])

    def test_animation_timeout_http_retains_pending_job_and_does_not_claim_failure_or_success(self):
        item = self.upload()
        self.animation.result = {"ok": False, "status": "pending", "error": "job_timeout",
                                 "prompt_id": "comfy-prompt-123", "message": "Animation is still queued or running. The job was not cancelled.",
                                 "artifact_path": "/private/not-completed.mp4", "artifact_id": "forged", "video_url": "/forged.mp4"}
        for target, payload, expected_status in (
            ("/api/chat", {"message": "/skill animation make the water ripple", "attachment_ids": [item["attachment_id"]]}, 200),
            ("/api/animation/generate", {"prompt": "make the water ripple", "attachment_ids": [item["attachment_id"]]}, 202),
        ):
            with self.subTest(target=target):
                status, _, result = self.json_request("POST", target, payload)
                self.assertEqual(status, expected_status)
                self.assertFalse(result["ok"])
                receipt = result["execution_receipt"]
                self.assertEqual(receipt["status"], "pending")
                self.assertTrue(receipt["started"])
                self.assertFalse(receipt["succeeded"])
                self.assertIsNone(receipt["error"])
                summary = receipt["result_summary"]
                self.assertEqual(summary["status"], "pending")
                self.assertEqual(summary["error"], "job_timeout")
                self.assertEqual(summary["prompt_id"], "comfy-prompt-123")
                self.assertFalse(summary["can_resubmit"])
                self.assertNotIn("forged", json.dumps(result))
                self.assertNotIn("/private/", json.dumps(result))
                if target == "/api/chat":
                    self.assertIn("comfy-prompt-123", result["message"])
                    self.assertIn("before submitting another render", result["message"])
                    self.assertEqual(result["metadata"]["animation_job"]["status"], "pending")
                    self.assertEqual(result["metadata"]["attachments"][0]["context_mode"], "submitted_to_skill")
                else:
                    self.assertEqual(result["prompt_id"], "comfy-prompt-123")
        self.assertEqual(len(self.animation.calls), 2, "Only the two explicit HTTP submissions may call the executor")
        self.assertEqual(self.transport.calls, [])

    def test_animation_failed_job_preserves_prompt_id_and_error_without_artifact_claim(self):
        self.animation.result = {"ok": False, "status": "failed", "error": "execution_failed",
                                 "prompt_id": "failed-comfy-job", "message": "ComfyUI failed to render the animation."}
        status, _, result = self.json_request("POST", "/api/chat", {"message": "/skill animation drifting clouds"})
        self.assertEqual(status, 200)
        receipt = result["execution_receipt"]
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(receipt["result_summary"]["prompt_id"], "failed-comfy-job")
        self.assertEqual(receipt["result_summary"]["error"], "execution_failed")
        self.assertIn("failed-comfy-job", result["message"])
        self.assertFalse(receipt["succeeded"])

    def test_unconfigured_cpu_host_is_blocked_without_fabricated_render(self):
        unconfigured = AnimationRunner(self.root / "cpu-runtime", env={}, uploads_root=self.uploads.root)
        with patch.object(server, "ANIMATION", unconfigured), patch("Zoeanimation.runner.urlopen", side_effect=AssertionError("No backend request is permitted")):
            status, _, health = self.json_request("GET", "/api/animation/health")
            self.assertEqual(status, 503)
            self.assertFalse(health["generation_ready"])
            for target, payload, expected_status in (
                ("/api/chat", {"message": "/skill animation render clouds"}, 200),
                ("/api/animation/generate", {"prompt": "render clouds"}, 503),
            ):
                with self.subTest(target=target):
                    status, _, result = self.json_request("POST", target, payload)
                    self.assertEqual(status, expected_status)
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["execution_receipt"]["status"], "blocked")
                    self.assertFalse(result["execution_receipt"]["started"])
                    self.assertFalse(result["execution_receipt"]["succeeded"])
        self.assert_no_model_or_executor_calls()
        self.assertFalse(unconfigured.artifacts_root.exists())

    def test_followup_rehydrates_current_session_upload_without_saving_paths(self):
        item = self.upload()
        self.json_request("POST", "/api/chat", {"message": "Describe this picture", "attachment_ids": [item["attachment_id"]]})
        status, _, result = self.json_request("POST", "/api/chat", {"message": "Look at it again and describe the colors"})
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        messages = self.transport.calls[-1]["messages"]
        image_parts = [part for message in messages if isinstance(message.get("content"), list)
                       for part in message["content"] if part.get("type") == "input_image"]
        self.assertTrue(image_parts, "An available prior upload should remain visible during a follow-up")
        self.assertEqual(base64.b64decode(image_parts[0]["image_url"].split(",", 1)[1]), PNG)
        self.assertNotIn(str(self.root), json.dumps(self.runtime.snapshot()["messages"]))

    def test_private_history_and_no_id_followups_require_owner_after_upload(self):
        item = self.upload(b"Confidential project budget: 42.", "budget.txt")
        self.json_request("POST", "/api/chat", {"message": "Read the budget", "attachment_ids": [item["attachment_id"]]})
        self.transport.calls.clear()
        for method, target, payload in (("POST", "/api/chat", {"message": "What budget did I upload?"}),
                                        ("GET", "/api/state", None)):
            with self.subTest(target=target):
                status, _, result = self.json_request(method, target, payload, authorized=False)
                self.assertEqual(status, 401)
                self.assertEqual(result["error"], "owner_session_required")
        self.assert_no_model_or_executor_calls()
        status, _, result = self.json_request("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_private_dialogue_stays_owner_scoped_after_attachment_rows_age_out(self):
        item = self.upload(b"Confidential budget: 42.", "budget.txt")
        self.json_request("POST", "/api/chat", {"message": "Read the budget", "attachment_ids": [item["attachment_id"]]})
        for index in range(13):
            self.json_request("POST", "/api/chat", {"message": f"Continue discussing the plan, turn {index}"})
        self.assertFalse(any(message["attachments"] for message in self.runtime.snapshot()["messages"]))
        before_calls = len(self.transport.calls)
        for method, target, payload in (("POST", "/api/chat", {"message": "What budget did we discuss?"}),
                                        ("GET", "/api/state", None)):
            with self.subTest(target=target):
                status, _, result = self.json_request(method, target, payload, authorized=False)
                self.assertEqual(status, 401)
                self.assertEqual(result["error"], "owner_session_required")
        self.assertEqual(len(self.transport.calls), before_calls)

    def test_concurrent_private_chat_cannot_enter_unauthorized_public_request(self):
        item = self.upload(b"Confidential budget: 42.", "budget.txt")
        entered, release = threading.Event(), threading.Event()
        original_resolve = self.uploads.resolve

        def pause_public_resolution(ids):
            if ids == [] and not entered.is_set():
                entered.set()
                if not release.wait(3):
                    raise AssertionError("Private-chat race setup timed out")
            return original_resolve(ids)

        with patch.object(self.uploads, "resolve", side_effect=pause_public_resolution), ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(self.json_request, "POST", "/api/chat", {"message": "Review the previous context"}, authorized=False)
            try:
                self.assertTrue(entered.wait(3), "Public request did not reach the controlled boundary")
                status, _, result = self.json_request("POST", "/api/chat", {"message": "Read this budget", "attachment_ids": [item["attachment_id"]]})
                self.assertEqual(status, 200)
                self.assertTrue(result["ok"])
            finally:
                release.set()
            status, _, result = pending.result(timeout=5)
        self.assertEqual(status, 401)
        self.assertEqual(result["error"], "owner_session_required")
        self.assertEqual(len(self.transport.calls), 1)

    def test_concurrent_private_chat_cannot_leak_through_state_snapshot(self):
        item = self.upload(b"Confidential budget: 42.", "budget.txt")
        entered, release = threading.Event(), threading.Event()
        original_snapshot = self.runtime.snapshot

        def pause_snapshot(*args, **kwargs):
            if not entered.is_set():
                entered.set()
                if not release.wait(3):
                    raise AssertionError("Private-state race setup timed out")
            return original_snapshot(*args, **kwargs)

        with patch.object(self.runtime, "snapshot", side_effect=pause_snapshot), ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(self.json_request, "GET", "/api/state", authorized=False)
            try:
                self.assertTrue(entered.wait(3), "State request did not reach the controlled boundary")
                status, _, result = self.json_request("POST", "/api/chat", {"message": "Read this budget", "attachment_ids": [item["attachment_id"]]})
                self.assertEqual(status, 200)
                self.assertTrue(result["ok"])
            finally:
                release.set()
            status, _, result = pending.result(timeout=5)
        self.assertEqual(status, 401)
        self.assertEqual(result["error"], "owner_session_required")

    def test_slow_snapshot_health_check_keeps_avatar_events_responsive(self):
        entered, release = threading.Event(), threading.Event()

        def slow_health():
            entered.set()
            if not release.wait(3):
                raise AssertionError("Health-check responsiveness setup timed out")
            return {"ok": True, "generation_ready": True}

        with patch.object(self.animation, "health", side_effect=slow_health), ThreadPoolExecutor(max_workers=2) as executor:
            snapshot = executor.submit(self.json_request, "GET", "/api/state")
            try:
                self.assertTrue(entered.wait(3), "Snapshot did not reach its health check")
                avatar = executor.submit(self.json_request, "POST", "/api/avatar/event", {"event_type": "nod"})
                status, _, result = avatar.result(timeout=1)
                self.assertEqual(status, 200)
                self.assertTrue(result["ok"])
            finally:
                release.set()
            status, _, result = snapshot.result(timeout=5)
        self.assertEqual(status, 200)
        self.assertIn("avatar", result)


if __name__ == "__main__":
    unittest.main()
