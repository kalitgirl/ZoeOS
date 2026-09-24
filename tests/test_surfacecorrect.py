"""Image fixtures and substituted model calls; no real inference or downloads."""
from contextlib import ExitStack
import hashlib
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from skills.imagegen.v1_editor import V1EditorConfig
from skills.surfacecorrect.service import PERMISSIONS, SurfaceCorrectError, SurfaceCorrectRunner, chat_payload
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry
from zoeos_ui.runtime import ZoeVisualRuntime

ROOT = Path(__file__).resolve().parents[1]
SERVICE = "skills.surfacecorrect.service"
EDITOR = "skills.imagegen.v1_editor"


class NoModelTransport:
    def health(self):
        return {"ok": True, "provider": "test"}

    def generate(self, *args, **kwargs):
        raise AssertionError("A routed skill must not invoke model conversation")


class SurfaceCorrectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.reference = Image.new("RGB", (32, 32), "white")
        draw = ImageDraw.Draw(self.reference)
        draw.polygon([(4, 3), (26, 8), (18, 26), (8, 21)], fill="black")
        draw.rectangle((10, 9, 15, 14), fill="white")
        self.reference_path = self.root / "tattoo  reference.png"
        self.reference.save(self.reference_path)
        self.original = Image.new("RGB", (96, 64), (210, 180, 160))
        self.original.paste(self.reference, (8, 8))
        self.source = self.root / "source  portrait.png"
        self.original.save(self.source)
        self.runner = SurfaceCorrectRunner(self.root / "outputs")
        self.payload = {
            "source_image": str(self.source),
            "tattoo_targets": [{"target_id": "arm", "reference_source": str(self.reference_path), "bbox": [8, 8, 40, 40]}],
            "seed": 42, "tattoo_similarity_threshold": 0.99,
        }
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        config = V1EditorConfig(str(self.root), style_adapter_path=str(self.root), local_files_only=False)
        self.stack.enter_context(patch(EDITOR + ".V1EditorConfig.from_env", return_value=config))
        self.backend = self.stack.enter_context(patch(EDITOR + ".inpaint_with_references"))
        registry, _ = SkillRegistry.discover(ROOT / "skills")
        self.session = ZoeCognitiveSession(
            registry, ZoeOrchestrator(registry, ConnectivityState(False)), transport=NoModelTransport(),
            bindings={"surfacecorrect": SkillBinding(self.runner.execute, PERMISSIONS, payload_builder=chat_payload)},
        )
        self.runtime = ZoeVisualRuntime(cognitive_session=self.session)

    def correct(self, **kwargs):
        return self.payload | {"action": "correct", "execute": True} | kwargs

    def ready(self):
        self.stack.enter_context(patch(SERVICE + ".tattoo_detail_status", return_value={"ready": True, "blockers": []}))

    def no_outputs(self):
        self.assertFalse(self.runner.runtime_root.exists() and list(self.runner.runtime_root.iterdir()))

    def matching_candidate(self, size=(96, 64)):
        candidate = Image.new("RGB", size, (30, 60, 90))
        candidate.paste(self.reference, (8, 8))
        return candidate

    def test_default_plan_does_not_execute_or_write(self):
        result = self.runner.execute(self.payload)
        self.assertEqual(result["action"], "plan")
        self.assertEqual(result["provenance"]["source_sha256"], hashlib.sha256(self.source.read_bytes()).hexdigest())
        json.dumps(result, allow_nan=False)
        self.backend.assert_not_called()
        self.no_outputs()

    def test_rejects_invalid_geometry_references_and_controls(self):
        target = self.payload["tattoo_targets"][0]
        variants = [
            {"tattoo_targets": []},
            {"tattoo_targets": [target | {"bbox": [-1, 8, 40, 40]}]},
            {"tattoo_targets": [target | {"bbox": [8, 8, 97, 40]}]},
            {"tattoo_targets": [target | {"bbox": [8, 8, True, 40]}]},
            {"tattoo_targets": [target, target]},
            {"tattoo_targets": [target | {"reference_source": str(self.root / "missing.png")}]},
            {"tattoo_similarity_retries": 7}, {"tattoo_similarity_retries": True},
            {"tattoo_similarity_threshold": float("nan")}, {"seed": -1},
            {"action": "correct", "execute": "true"},
        ]
        for variant in variants:
            with self.subTest(variant=variant), self.assertRaises(SurfaceCorrectError):
                self.runner.execute(self.payload | variant)
        self.backend.assert_not_called()
        self.no_outputs()

    def test_chat_preserves_json_path_spaces_and_records_receipt(self):
        message = "/skill surfacecorrect " + json.dumps(self.payload)
        result = self.runtime.chat(message)
        self.assertTrue(result["ok"], result)
        receipt = result["execution_receipt"]
        self.assertEqual(receipt["status"], "succeeded")
        self.assertEqual(receipt["result_summary"]["plan"]["targets"][0]["reference_source"], str(self.reference_path.resolve()))
        json.dumps(result, allow_nan=False)

    def test_real_verification_saves_report_without_image(self):
        result = self.runner.execute(self.payload | {"action": "verify"})
        self.assertTrue(result["verified"])
        path = self.runner.artifact_path(result["artifact_id"], "report")
        self.assertEqual(json.loads(path.read_text()), result)
        self.assertIsNone(self.runner.artifact_path(result["artifact_id"], "image"))
        self.backend.assert_not_called()

    def test_verification_reports_mismatch_as_a_result(self):
        Image.new("RGB", self.original.size, "white").save(self.source)
        result = self.runner.execute(self.payload | {"action": "verify"})
        self.assertTrue(result["ok"])
        self.assertFalse(result["verified"])
        self.assertIn("below", result["message"])
        self.assertNotIn("image_url", result)

    def test_correction_preserves_outside_pixels_references_and_offline_config(self):
        self.ready()
        snapshots = []
        original_bytes = self.reference_path.read_bytes()

        def edit(prompt, **kwargs):
            for key in ("identity_references", "style_references"):
                for reference in kwargs[key]:
                    path = Path(reference["source"])
                    self.assertEqual(path.read_bytes(), original_bytes)
                    snapshots.append(path)
            return {"ok": True, "images": [self.matching_candidate()]}

        self.backend.side_effect = edit
        refs = [{"source": str(self.reference_path), "strength": 0.75}]
        result = self.runner.execute(self.correct(identity_references=refs, style_references=refs))
        self.assertTrue(result["verified"])
        saved_path = self.runner.artifact_path(result["artifact_id"])
        with Image.open(saved_path) as saved:
            self.assertEqual(saved.tobytes(), self.original.tobytes())
        call = self.backend.call_args.kwargs
        self.assertEqual(call["seed"], 2042)
        self.assertTrue(call["config"].local_files_only)
        self.assertEqual([reference["strength"] for reference in call["identity_references"]], [0.75])
        self.assertEqual([reference["strength"] for reference in call["style_references"]], [0.75, 1.0])
        self.assertTrue(snapshots)
        self.assertTrue(all(not path.exists() for path in snapshots))
        self.assertEqual(call["style_references"][-1]["strength"], 1.0)
        self.assertEqual(result["output_sha256"], hashlib.sha256(saved_path.read_bytes()).hexdigest())
        self.assertEqual(json.loads(self.runner.artifact_path(result["artifact_id"], "report").read_text()), result)

    def test_bounded_retries_reject_bad_output_without_publication(self):
        self.ready()
        self.backend.return_value = {"ok": True, "images": [Image.new("RGB", self.original.size, "white")]}
        with self.assertRaisesRegex(SurfaceCorrectError, "final tattoo-similarity"):
            self.runner.execute(self.correct(tattoo_similarity_retries=2))
        self.assertEqual([c.kwargs["seed"] for c in self.backend.call_args_list], [2042, 3043, 3044])
        self.no_outputs()

    def test_final_verification_catches_later_pass_damaging_earlier_target(self):
        self.ready()
        first = self.original.copy()
        second = Image.new("RGB", self.original.size, "white")
        second.paste(self.reference, (56, 8))
        self.backend.side_effect = [{"ok": True, "images": [first]}, {"ok": True, "images": [second]}]
        targets = self.payload["tattoo_targets"] + [{
            "target_id": "other-arm", "reference_source": str(self.reference_path), "bbox": [56, 8, 88, 40],
        }]
        with self.assertRaisesRegex(SurfaceCorrectError, "final tattoo-similarity"):
            self.runner.execute(self.correct(tattoo_targets=targets, tattoo_similarity_retries=0))
        self.assertEqual(self.backend.call_count, 2)
        self.no_outputs()

    def test_backend_failure_cannot_become_success_receipt_even_with_image(self):
        self.ready()
        self.backend.return_value = {"ok": False, "images": [self.matching_candidate()]}
        turn = self.session.respond("/skill surfacecorrect " + json.dumps(self.correct()))
        self.assertFalse(turn.ok)
        self.assertEqual(turn.execution_receipt["status"], "failed")
        self.assertIn("backend did not complete", turn.message)
        self.backend.assert_called_once()
        self.no_outputs()

    def test_wrong_dimensions_and_missing_images_fail(self):
        self.ready()
        for images in ([], [self.matching_candidate((96, 65))]):
            with self.subTest(images=len(images)):
                self.backend.return_value = {"ok": True, "images": images}
                with self.assertRaises(SurfaceCorrectError):
                    self.runner.execute(self.correct(tattoo_similarity_retries=0))
                self.no_outputs()

    def test_missing_models_fail_before_backend_call(self):
        with patch(SERVICE + ".tattoo_detail_status", return_value={"ready": False, "blockers": ["model_missing"]}):
            with self.assertRaisesRegex(SurfaceCorrectError, "model_missing"):
                self.runner.execute(self.correct())
        self.backend.assert_not_called()
        self.no_outputs()

    def test_report_write_failure_cleans_up_image(self):
        self.ready()
        self.backend.return_value = {"ok": True, "images": [self.matching_candidate()]}
        with patch.object(Path, "write_text", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(SurfaceCorrectError, "disk full"):
                self.runner.execute(self.correct())
        self.no_outputs()


class SurfaceCorrectHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from zoeos_ui import server
        cls.module = server
        cls.temp = tempfile.TemporaryDirectory()
        cls.runner = SurfaceCorrectRunner(Path(cls.temp.name))
        cls.stack = ExitStack()
        cls.stack.enter_context(patch.object(server, "SURFACECORRECT", cls.runner))
        cls.stack.enter_context(patch.object(server.COGNITIVE, "execution_event_hook", None))
        cls.stack.enter_context(patch.dict(server.COGNITIVE.bindings, {
            "surfacecorrect": SkillBinding(cls.runner.execute, PERMISSIONS, payload_builder=chat_payload),
        }))
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), server.ZoeHandler)
        cls.thread = Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=5)
        cls.http.server_close()
        cls.stack.close()
        cls.temp.cleanup()

    def request(self, path, body=None, authorized=False, origin=None):
        headers = {"Content-Type": "application/json"}
        if authorized:
            headers["X-ZoeOS-Owner-Token"] = self.module.OWNER_SESSION.token
        if origin:
            headers["Origin"] = origin
        connection = HTTPConnection("127.0.0.1", self.http.server_port, timeout=5)
        try:
            connection.request("POST" if body is not None else "GET", path,
                               json.dumps(body) if body is not None else None, headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_owner_gate_covers_chat_health_artifacts_and_origin(self):
        for message in ("/skill surfacecorrect help", "ZoeSurfaceCorrect help", "verify this tattoo"):
            self.assertEqual(self.request("/api/chat", {"message": message})[0], 401)
        self.assertEqual(self.request("/api/surfacecorrect/health")[0], 401)
        self.assertEqual(self.request("/api/surfacecorrect/artifact?artifact_id=anything")[0], 401)
        self.assertEqual(self.request("/api/chat", {"message": "/skill surfacecorrect help"},
                                     authorized=True, origin="https://example.invalid")[0], 401)
        status, _, raw = self.request("/api/chat", {"message": "/skill surfacecorrect help"}, authorized=True)
        self.assertEqual(status, 200)
        result = json.loads(raw)
        self.assertTrue(result["ok"])
        self.assertEqual(result["execution_receipt"]["status"], "succeeded")
        self.assertEqual(self.request("/api/chat", {"message": "wave"})[0], 200)

    def test_artifact_routes_serve_only_known_ids_and_kinds(self):
        result = self.runner._save({"ok": True, "verified": True}, Image.new("RGB", (2, 2)))
        status, headers, raw = self.request(result["image_url"], authorized=True)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertTrue(raw.startswith(b"\x89PNG"))
        status, _, raw = self.request(result["report_url"], authorized=True)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), result)
        for suffix in ("artifact_id=../../README", "artifact_id=" + result["artifact_id"] + "&kind=other"):
            self.assertEqual(self.request("/api/surfacecorrect/artifact?" + suffix, authorized=True)[0], 404)


if __name__ == "__main__":
    unittest.main()
