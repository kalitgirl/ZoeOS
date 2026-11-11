"""Owner-scoped animation installation routes, without real downloads."""

from concurrent.futures import ThreadPoolExecutor
import copy
import http.client
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from Zoeanimation.runner import AnimationRunner
from zoeos_integration.zoecode_host import OwnerSessionGate
from zoeos_ui.runtime import ZoeVisualRuntime
from zoeos_ui import server


class StubAnimation:
    def __init__(self):
        self.calls = []
        self.report = {"ok": False, "generation_ready": False, "render_verified": False,
                       "status": "unconfigured", "blockers": ["backend_not_running"]}

    def health(self):
        self.calls.append("health")
        return copy.deepcopy(self.report)


class StubBackendManager:
    """A worker held at a controlled boundary, rather than a real installer."""

    def __init__(self):
        self.calls = []
        self.busy = False
        self.failed = False
        self.worker = None
        self.release = threading.Event()
        self.completed = threading.Event()
        self.report = {"ok": True, "installed": False, "running": False,
                       "phase": "not_installed", "message": "Install the local animation backend."}

    def status(self):
        self.calls.append("status")
        return dict(self.report)

    def _begin(self, operation):
        self.calls.append(operation)
        if self.busy or self.worker is not None and self.worker.is_alive():
            return {**self.report, "ok": False, "accepted": False,
                    "phase": "installing", "message": "An operation is already running."}
        if self.failed:
            return {**self.report, "ok": False, "accepted": False,
                    "phase": "failed", "message": "The operation could not be started."}
        self.report.update(phase="installing" if operation == "install" else "starting",
                           message="The background operation has started.")

        def work():
            self.release.wait(5)
            self.completed.set()

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()
        return {**self.report, "ok": True, "accepted": True}

    def install(self):
        return self._begin("install")

    def start(self):
        return self._begin("start")

    def close(self):
        self.release.set()
        if self.worker is not None:
            self.worker.join(timeout=3)


class AnimationSetupHTTPTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.manager = StubBackendManager()
        self.addCleanup(self.manager.close)
        self.animation = StubAnimation()
        self.runtime = ZoeVisualRuntime()
        self.gate = OwnerSessionGate(token="local-animation-setup-test-owner")
        globals_patch = patch.multiple(server, ANIMATION_BACKEND=self.manager, ANIMATION=self.animation,
                                       RUNTIME=self.runtime, OWNER_SESSION=self.gate, create=True)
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
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
            outgoing.setdefault("Content-Type", "application/json")
        connection = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=3)
        try:
            connection.request(method, target, body, outgoing)
            response = connection.getresponse()
            raw = response.read()
            return response.status, dict(response.getheaders()), json.loads(raw)
        finally:
            connection.close()

    def test_owner_gate_precedes_status_health_install_and_start(self):
        for method, target, body in (("GET", "/api/animation/setup", None),
                                     ("POST", "/api/animation/setup/install", {}),
                                     ("POST", "/api/animation/setup/start", {})):
            with self.subTest(target=target):
                status, _, result = self.request(method, target, body, authorized=False)
                self.assertEqual(status, 401)
                self.assertEqual(result["error"], "owner_session_required")
        self.assertEqual(self.manager.calls, [])
        self.assertEqual(self.animation.calls, [])

    def test_status_distinguishes_installation_from_generation_readiness(self):
        self.manager.report.update(installed=True, running=True, phase="running", message="Backend process is running.")
        status, headers, result = self.request("GET", "/api/animation/setup")
        self.assertEqual(status, 200)
        self.assertTrue(result["ok"])
        self.assertTrue(result["installed"])
        self.assertTrue(result["running"])
        self.assertEqual(result["phase"], "running")
        self.assertEqual(result["message"], "Backend process is running.")
        self.assertEqual(result["health"], self.animation.report)
        self.assertFalse(result["health"]["generation_ready"])
        self.assertFalse(result["health"]["render_verified"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(self.manager.calls, ["status"])
        self.assertEqual(self.animation.calls, ["health"])

    def test_status_reports_actual_model_ready_health_without_render_claim(self):
        self.manager.report.update(installed=True, running=True, phase="running")
        self.animation.report.update(ok=True, generation_ready=True, blockers=[], status="ready")
        status, _, result = self.request("GET", "/api/animation/setup")
        self.assertEqual(status, 200)
        self.assertTrue(result["health"]["generation_ready"])
        self.assertFalse(result["health"]["render_verified"])

    def test_install_acceptance_returns_before_background_work_finishes(self):
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(self.request, "POST", "/api/animation/setup/install", {})
            try:
                status, _, result = pending.result(timeout=1)
                self.assertEqual(status, 202)
                self.assertTrue(result["ok"])
                self.assertFalse(self.manager.completed.is_set())
                self.assertTrue(self.manager.worker.is_alive())
                status, _, result = self.request("GET", "/api/animation/setup")
                self.assertEqual(status, 200)
                self.assertEqual(result["phase"], "installing")
                self.assertFalse(result["installed"])
            finally:
                self.manager.release.set()
        self.assertEqual(self.manager.calls.count("install"), 1)

    def test_start_is_a_separate_allowlisted_background_operation(self):
        self.manager.report.update(installed=True, phase="installed")
        status, _, result = self.request("POST", "/api/animation/setup/start", {})
        self.assertEqual(status, 202)
        self.assertTrue(result["ok"])
        self.assertEqual(self.manager.calls, ["start"])
        self.assertTrue(self.manager.worker.is_alive())
        self.assertFalse(self.manager.completed.is_set())

    def test_busy_or_failed_operations_return_conflict(self):
        for flag in ("busy", "failed"):
            setattr(self.manager, flag, True)
            try:
                for operation in ("install", "start"):
                    with self.subTest(flag=flag, operation=operation):
                        status, _, result = self.request("POST", "/api/animation/setup/" + operation, {})
                        self.assertEqual(status, 409)
                        self.assertFalse(result["ok"])
                        self.assertFalse(result["accepted"])
                        self.assertIsNone(self.manager.worker)
            finally:
                setattr(self.manager, flag, False)

    def test_inflight_install_rejects_duplicate_install_and_start(self):
        status, _, result = self.request("POST", "/api/animation/setup/install", {})
        self.assertEqual(status, 202)
        worker = self.manager.worker
        for operation in ("install", "start"):
            with self.subTest(operation=operation):
                status, _, result = self.request("POST", "/api/animation/setup/" + operation, {})
                self.assertEqual(status, 409)
                self.assertFalse(result["accepted"])
                self.assertIs(self.manager.worker, worker)
        self.assertFalse(self.manager.completed.is_set())

    def test_browser_paths_commands_and_configuration_are_rejected(self):
        overrides = [
            {"path": "/tmp/browser-chosen-install"},
            {"root": "../../outside"},
            {"command": "touch browser-controlled-file"},
            {"backend_url": "http://example.invalid"},
            {"model_repo": "browser/selected-repository"},
            {"force": True},
        ]
        for operation in ("install", "start"):
            for body in overrides:
                with self.subTest(operation=operation, field=next(iter(body))):
                    status, _, result = self.request("POST", "/api/animation/setup/" + operation, body)
                    self.assertEqual(status, 400)
                    self.assertFalse(result["ok"])
        self.assertEqual(self.manager.calls, [])
        self.assertIsNone(self.manager.worker)

    def test_non_object_or_malformed_json_never_launches_a_worker(self):
        bodies = [b"[]", b"null", b'"install"', b"true", b"{invalid"]
        for operation in ("install", "start"):
            for body in bodies:
                with self.subTest(operation=operation, body=body):
                    status, _, result = self.request("POST", "/api/animation/setup/" + operation, body,
                                                     headers={"Content-Type": "application/json"})
                    self.assertEqual(status, 400)
                    self.assertFalse(result["ok"])
        self.assertEqual(self.manager.calls, [])

    def test_browser_query_parameters_cannot_control_installation(self):
        for operation in ("install", "start"):
            with self.subTest(operation=operation):
                status, _, result = self.request("POST", "/api/animation/setup/" + operation + "?path=../../outside", {})
                self.assertEqual(status, 400)
                self.assertFalse(result["ok"])
        self.assertEqual(self.manager.calls, [])

    def test_slow_setup_health_does_not_hold_runtime_avatar_lock(self):
        entered, release = threading.Event(), threading.Event()

        def slow_health():
            entered.set()
            if not release.wait(3):
                raise AssertionError("Setup health boundary timed out")
            return copy.deepcopy(self.animation.report)

        with patch.object(self.animation, "health", side_effect=slow_health), ThreadPoolExecutor(max_workers=2) as executor:
            pending = executor.submit(self.request, "GET", "/api/animation/setup")
            try:
                self.assertTrue(entered.wait(3), "Setup status did not reach animation health")
                avatar = executor.submit(self.request, "POST", "/api/avatar/event", {"event_type": "nod"})
                status, _, result = avatar.result(timeout=1)
                self.assertEqual(status, 200)
                self.assertTrue(result["ok"])
            finally:
                release.set()
            status, _, result = pending.result(timeout=5)
        self.assertEqual(status, 200)
        self.assertFalse(result["health"]["generation_ready"])

    def test_configured_callback_refreshes_running_executor_without_restart(self):
        config = self.root / ".zoeos_runtime" / "animation" / "backend.json"
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({"comfyui_url": "http://127.0.0.1:8188"}))
        runner = AnimationRunner(self.root / "runtime", env={}, uploads_root=self.root / "uploads")
        self.assertEqual(runner.backend_url, "")
        with patch.object(server, "PROJECT_ROOT", self.root), patch.object(server, "ANIMATION", runner), patch.dict(os.environ, {"ZOEANIMATION_COMFYUI_URL": ""}):
            server._refresh_animation_backend()
            self.assertIs(server.ANIMATION, runner)
            self.assertEqual(runner.backend_url, "http://127.0.0.1:8188")
            self.assertEqual(runner.env["ZOEANIMATION_COMFYUI_URL"], "http://127.0.0.1:8188")
            config.write_text(json.dumps({"comfyui_url": "http://127.0.0.1:8189"}))
            server._refresh_animation_backend()
            self.assertIs(server.ANIMATION, runner)
            self.assertEqual(runner.backend_url, "http://127.0.0.1:8189")
            self.assertIs(server.RUNTIME, self.runtime)


if __name__ == "__main__":
    unittest.main()
