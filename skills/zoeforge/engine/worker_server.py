from __future__ import annotations

import argparse
import base64
import hmac
import json
import os
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from live_generation_backend import LiveHunyuanRunner


MAX_REQUEST_BYTES = int(os.environ.get("KALIFORGE3D_WORKER_MAX_BYTES", str(40 * 1024 * 1024)))


def _json(handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    raw = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(raw)


def _local_health() -> dict:
    repo_value = os.environ.get("KALIFORGE3D_HUNYUAN_REPO")
    repo = Path(repo_value).expanduser() if repo_value else None
    report = {"ok": False, "mode": "gpu_worker", "repo": str(repo) if repo else None, "repo_exists": bool(repo and repo.is_dir())}
    try:
        import torch

        report["torch"] = torch.__version__
        report["cuda"] = bool(torch.cuda.is_available())
        if torch.cuda.is_available():
            report["gpu"] = torch.cuda.get_device_name(0)
            report["vram_gb"] = round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2)
    except Exception as exc:
        report["torch_error"] = str(exc)
    report["ok"] = bool(report["repo_exists"] and report.get("cuda"))
    if not report["ok"]:
        report["message"] = "CUDA and KALIFORGE3D_HUNYUAN_REPO are required on the worker."
    return report


class ZoeForgeWorkerHandler(BaseHTTPRequestHandler):
    server_version = "ZoeForgeWorker/1.1"

    def log_message(self, fmt, *args):
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def _authorized(self) -> bool:
        expected = os.environ.get("KALIFORGE3D_WORKER_TOKEN")
        if not expected:
            return True
        actual = self.headers.get("Authorization", "")
        return hmac.compare_digest(actual, f"Bearer {expected}")

    def do_GET(self):
        if not self._authorized():
            return _json(self, 401, {"ok": False, "error": "unauthorized"})
        if urlparse(self.path).path == "/health":
            report = _local_health()
            return _json(self, 200 if report["ok"] else 503, report)
        return _json(self, 404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        if not self._authorized():
            return _json(self, 401, {"ok": False, "error": "unauthorized"})
        if urlparse(self.path).path != "/generate":
            return _json(self, 404, {"ok": False, "error": "not_found"})
        health = _local_health()
        if not health["ok"]:
            return _json(self, 503, health)

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_REQUEST_BYTES:
                return _json(self, 413, {"ok": False, "error": "request_too_large"})
            payload = json.loads(self.rfile.read(length))
            if payload.get("strict_one_character") is not True or payload.get("subject_count") != 1:
                return _json(self, 400, {"ok": False, "error": "strict_one_character_required"})
            encoded_views = payload.get("views") or {}
            if not {"front", "back"}.issubset(encoded_views) or not ({"left", "right"} & set(encoded_views)):
                return _json(self, 400, {"ok": False, "error": "front_back_profile_required"})

            with tempfile.TemporaryDirectory(prefix="zoeforge-worker-") as temporary:
                root = Path(temporary)
                roles = []
                for slot, encoded in encoded_views.items():
                    if slot not in {"front", "back", "left", "right", "three_quarter_reference"}:
                        continue
                    raw = base64.b64decode(encoded["content_base64"], validate=True)
                    if len(raw) < 1024:
                        raise ValueError(f"view_too_small:{slot}")
                    image = root / f"{slot}.jpeg"
                    image.write_bytes(raw)
                    role = "side" if slot in {"left", "right"} else (
                        "three_quarter" if slot == "three_quarter_reference" else slot
                    )
                    roles.append({"role": role, "image": str(image)})

                fusion = root / "fusion_manifest.json"
                fusion.write_text(json.dumps({
                    "schema": "kaliforge3d.fusion.v0.3",
                    "subject_count": 1,
                    "strict_one_character": True,
                    "views": roles,
                }, indent=2))
                output = root / "generated"
                result = LiveHunyuanRunner()._generate_local(json.loads(fusion.read_text()), output)
                response = dict(result.__dict__)
                model_path = response.get("model_path")
                if result.ok and model_path and Path(model_path).is_file():
                    model = Path(model_path)
                    response["model_name"] = "character_raw.glb"
                    response["model_base64"] = base64.b64encode(model.read_bytes()).decode("ascii")
                    response["model_path"] = None
                return _json(self, 200 if result.ok else 500, response)
        except Exception as exc:
            return _json(self, 400, {"ok": False, "error": str(exc)})


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run a private ZoeForge CUDA worker")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8891)
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), ZoeForgeWorkerHandler)
    print(f"ZoeForge worker: http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
