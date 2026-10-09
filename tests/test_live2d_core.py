"""The browser receives only the separately installed, checksum-pinned Core."""
import hashlib
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from zoeos_ui import live2d_core
from zoeos_ui.live2d_core import LocalCubismCore


class LocalCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = LocalCubismCore(self.root)
        self.env = patch.dict(os.environ, {"ZOEOS_CUBISM_CORE_FILE": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_missing_runtime_does_not_claim_available_or_leak_local_paths(self):
        report = self.store.status()
        self.assertFalse(report["available"])
        self.assertFalse(report["bundled"])
        self.assertEqual(report["error"], "cubism_core_not_installed")
        self.assertNotIn(str(self.root), str(report))

    def test_wrong_or_oversized_installation_is_rejected(self):
        path = self.root / "bad.js"
        with patch.dict(os.environ, {"ZOEOS_CUBISM_CORE_FILE": str(path)}):
            for raw in (b"untrusted script", b"x" * live2d_core.CORE_BYTES,
                        b"x" * (live2d_core.CORE_BYTES + 1)):
                path.write_bytes(raw)
                self.assertEqual(self.store.read(), (None, "cubism_core_integrity_mismatch"))

    def test_matching_bytes_serve_from_default_or_configured_location(self):
        # Fixture-specific pins test the acceptance path without redistributing Core.
        raw = b"test runtime fixture"
        path = self.root / ".zoeos_runtime/live2d/live2dcubismcore.min.js"
        path.parent.mkdir(parents=True)
        path.write_bytes(raw)
        with patch.object(live2d_core, "CORE_BYTES", len(raw)), patch.object(
            live2d_core, "CORE_SHA256", hashlib.sha256(raw).hexdigest()
        ):
            self.assertEqual(self.store.read(), (raw, None))
            path.unlink()
            alternate = self.root / "sdk" / "Core.js"
            alternate.parent.mkdir()
            alternate.write_bytes(raw)
            with patch.dict(os.environ, {"ZOEOS_CUBISM_CORE_FILE": str(alternate)}):
                self.assertTrue(self.store.status()["available"])
                self.assertEqual(self.store.read(), (raw, None))

    def test_installed_version_pin_matches_export_qualification(self):
        import json
        root = Path(__file__).resolve().parents[1]
        summary = json.loads((root / "zoeos_ui/assets/live2d/zoe/export-draft/qualification-summary.json").read_text())
        self.assertEqual(live2d_core.CORE_SHA256, summary["qualification_tools"]["web_core_sha256"])

    def test_http_status_and_runtime_route_never_expose_unverified_script(self):
        from zoeos_ui import server

        class QuietHandler(server.ZoeHandler):
            def log_message(self, *_args):
                pass

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        thread = Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(server, "CUBISM_CORE", self.store):
                connection = HTTPConnection("127.0.0.1", httpd.server_port)
                connection.request("GET", "/api/live2d/core/status")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn(b'"available": false', response.read())
                connection.request("GET", live2d_core.CORE_URL)
                response = connection.getresponse()
                self.assertEqual(response.status, 503)
                self.assertNotIn(b"test runtime fixture", response.read())
                raw = b"test runtime fixture"
                path = self.root / ".zoeos_runtime/live2d/live2dcubismcore.min.js"
                path.parent.mkdir(parents=True)
                path.write_bytes(raw)
                with patch.object(live2d_core, "CORE_BYTES", len(raw)), patch.object(
                    live2d_core, "CORE_SHA256", hashlib.sha256(raw).hexdigest()
                ):
                    connection.request("GET", live2d_core.CORE_URL)
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    self.assertEqual(response.read(), raw)
                connection.request("GET", "/runtime/live2d/../voicegen/private.json")
                response = connection.getresponse()
                self.assertEqual(response.status, 404)
                response.read()
                connection.close()
        finally:
            httpd.shutdown()
            thread.join(timeout=3)
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
