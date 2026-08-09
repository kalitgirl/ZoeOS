import base64
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from skills.zoeforge.runner import ZoeForgeJob, ZoeForgeRunner


job = ZoeForgeJob.load("zoe-nautical-v1", ROOT / "skills" / "zoeforge" / "jobs")
assert job.character_name == "Zoe"
assert set(job.views) == {"front", "three_quarter", "side", "back"}
assert all(path.is_file() and path.stat().st_size > 1024 for path in job.views.values())

temporary = Path(tempfile.mkdtemp(prefix="zoeforge-test-"))
resolved = job.write_resolved_fusion(temporary / "resolved.json")
fusion = json.loads(resolved.read_text())
assert fusion["subject_count"] == 1
assert fusion["strict_one_character"] is True
assert all(Path(view["image"]).is_absolute() for view in fusion["views"])

runner = ZoeForgeRunner(
    job_root=ROOT / "skills" / "zoeforge" / "jobs",
    runtime_root=temporary / "runtime",
    engine_root=ROOT / "skills" / "zoeforge" / "engine",
)
preflight = runner.preflight()
assert preflight["job"]["ok"] is True
assert preflight["engine"]["ok"] is True
assert preflight["backend"]["mode"] in {"unconfigured", "local_process", "local_http", "error"}
assert runner.status()["state"] == "idle"


class FakeWorker(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _send(self, payload):
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        assert self.headers.get("Authorization") == "Bearer test-token"
        self._send({"ok": True, "mode": "fake_cuda_worker"})

    def do_POST(self):
        assert self.headers.get("Authorization") == "Bearer test-token"
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert payload["strict_one_character"] is True
        assert {"front", "back", "left"}.issubset(payload["views"])
        assert all(base64.b64decode(view["content_base64"]) for view in payload["views"].values())
        fake_glb = b"glTF" + (b"\0" * 5000)
        self._send({"ok": True, "model_base64": base64.b64encode(fake_glb).decode(), "attempts": []})


worker = ThreadingHTTPServer(("127.0.0.1", 0), FakeWorker)
worker_thread = threading.Thread(target=worker.serve_forever, daemon=True)
worker_thread.start()
old_url = os.environ.get("KALIFORGE3D_LIVE_BACKEND_URL")
old_token = os.environ.get("KALIFORGE3D_WORKER_TOKEN")
try:
    os.environ["KALIFORGE3D_LIVE_BACKEND_URL"] = f"http://127.0.0.1:{worker.server_port}"
    os.environ["KALIFORGE3D_WORKER_TOKEN"] = "test-token"
    backend_module = runner._load_engine_module("live_generation_backend")
    backend = backend_module.LiveHunyuanRunner()
    assert backend.preflight()["ok"] is True
    remote = backend.generate(resolved, temporary / "remote")
    assert remote.ok is True and Path(remote.model_path).stat().st_size > 4096
finally:
    worker.shutdown()
    worker.server_close()
    if old_url is None:
        os.environ.pop("KALIFORGE3D_LIVE_BACKEND_URL", None)
    else:
        os.environ["KALIFORGE3D_LIVE_BACKEND_URL"] = old_url
    if old_token is None:
        os.environ.pop("KALIFORGE3D_WORKER_TOKEN", None)
    else:
        os.environ["KALIFORGE3D_WORKER_TOKEN"] = old_token

manifest = json.loads((ROOT / "skills" / "zoeforge" / "manifest.json").read_text())
assert manifest["entrypoint"] == "skills.zoeforge.runner:main"
assert "tests/smoke_test_zoeforge.py" in manifest["tests"]

server = (ROOT / "zoeos_ui" / "server.py").read_text()
index = (ROOT / "zoeos_ui" / "web" / "index.html").read_text()
app = (ROOT / "zoeos_ui" / "web" / "app.js").read_text()
assert "/api/zoeforge/health" in server
assert "/api/zoeforge/generate" in server
assert "/api/zoeforge/status" in server
assert "ORCHESTRATOR.execute_skill" in server
assert 'id="zoeforgeGenerateBtn"' in index
assert "pollZoeForge" in app

print(json.dumps({
    "zoeforge_canonical_job": "pass",
    "zoeforge_strict_single_character": "pass",
    "zoeforge_bundled_engine": "pass",
    "zoeforge_preflight_truthfulness": "pass",
    "zoeforge_private_worker_round_trip": "pass",
    "zoeforge_api_contract": "pass",
    "zoeforge_generate_button": "pass",
}, indent=2))
