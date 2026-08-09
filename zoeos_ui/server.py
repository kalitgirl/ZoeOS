from __future__ import annotations

import argparse
import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from skills.zoeforge.runner import ZoeForgeRunner
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry
from .runtime import ZoeVisualRuntime

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
WEB = ROOT / "web"
ASSETS = ROOT / "assets"
RUNTIME = ZoeVisualRuntime()
ZOEFORGE = ZoeForgeRunner()
SKILL_REGISTRY, SKILL_IDS = SkillRegistry.discover(PROJECT_ROOT / "skills")


def _env_true(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


CONNECTIVITY = ConnectivityState(_env_true("ZOEOS_LIVE_WEB_AVAILABLE", False))
ORCHESTRATOR = ZoeOrchestrator(SKILL_REGISTRY, CONNECTIVITY, RUNTIME.avatar)
VERSION = str(json.loads((PROJECT_ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())["version"])
LEDGER_PATH = Path(os.getenv(
    "ZOEOS_EXECUTION_LEDGER",
    str(PROJECT_ROOT / ".zoeos_runtime" / "execution_learning.jsonl"),
))
EXECUTION_LEDGER = ExecutionLearningLedger(LEDGER_PATH)


def _forge_preflight(job_id: str = "zoe-nautical-v1") -> dict:
    return ZOEFORGE.preflight(job_id)


def _forge_healthy() -> bool:
    return bool(_forge_preflight().get("ok"))


def _forge_payload(_message: str) -> dict:
    return {"job_id": "zoe-nautical-v1"}


def _learning_status() -> dict:
    verification = EXECUTION_LEDGER.verify_integrity()
    if not verification.ok:
        return {
            "ok": False,
            "verification": verification.to_dict(),
            "summary": None,
            "signals": [],
        }
    try:
        return {
            "ok": True,
            "verification": verification.to_dict(),
            "summary": EXECUTION_LEDGER.summarize(),
            "signals": EXECUTION_LEDGER.learning_signals(),
        }
    except Exception as exc:
        return {
            "ok": False,
            "verification": verification.to_dict(),
            "summary": None,
            "signals": [],
            "error": f"{exc.__class__.__name__}: {exc}",
        }


COGNITIVE = ZoeCognitiveSession(
    SKILL_REGISTRY,
    ORCHESTRATOR,
    bindings={
        "forge": SkillBinding(
            executor=lambda payload: ZOEFORGE.submit(payload.get("job_id", "zoe-nautical-v1")),
            permissions=frozenset({"files.read", "workspace.write", "process.execute"}),
            health=_forge_healthy,
            payload_builder=_forge_payload,
        )
    },
    execution_event_hook=EXECUTION_LEDGER,
    learning_signals_provider=EXECUTION_LEDGER.learning_signals,
)
RUNTIME.attach_cognitive_session(COGNITIVE)


def _json(handler: BaseHTTPRequestHandler, status: int, payload: dict):
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(raw)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(raw)


class ZoeHandler(BaseHTTPRequestHandler):
    server_version = f"ZoeOS/{VERSION}"

    def log_message(self, fmt, *args):
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/state":
            return _json(self, 200, RUNTIME.snapshot())
        if parsed.path == "/api/avatar/capabilities":
            return _json(self, 200, {"ok": True, **RUNTIME.avatar.capabilities()})
        if parsed.path == "/api/cognitive/health":
            result = COGNITIVE.health()
            result["execution_learning"] = _learning_status()
            return _json(self, 200, result)
        if parsed.path == "/api/cognitive/learning":
            result = _learning_status()
            return _json(self, 200 if result.get("ok") else 409, result)
        if parsed.path == "/api/health":
            return _json(self, 200, {"ok": True, "service": "zoeos-ui", "version": VERSION})
        if parsed.path == "/api/zoeforge/health":
            job_id = str(query.get("job_id", ["zoe-nautical-v1"])[0])
            result = _forge_preflight(job_id)
            return _json(self, 200 if result.get("ok") else 503, result)
        if parsed.path == "/api/zoeforge/status":
            job_id = str(query.get("job_id", ["zoe-nautical-v1"])[0])
            result = ZOEFORGE.status(job_id)
            return _json(self, 200 if result.get("ok") else 400, result)
        if parsed.path == "/api/zoeforge/artifact":
            job_id = str(query.get("job_id", ["zoe-nautical-v1"])[0])
            kind = str(query.get("kind", ["glb"])[0])
            return self._serve_zoeforge_artifact(job_id, kind)
        if parsed.path == "/":
            return self._serve(WEB / "index.html")
        if parsed.path.startswith("/web/"):
            return self._serve(WEB / parsed.path.removeprefix("/web/"))
        if parsed.path.startswith("/assets/"):
            return self._serve(ASSETS / parsed.path.removeprefix("/assets/"))
        return _json(self, 404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 1_000_000)
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return _json(self, 400, {"ok": False, "error": "invalid_json"})

        if parsed.path == "/api/avatar/event":
            event_type = str(body.pop("event_type", "")).strip()
            if not event_type:
                return _json(self, 400, {"ok": False, "error": "event_type_required"})
            try:
                return _json(self, 200, RUNTIME.event(event_type, **body))
            except (TypeError, ValueError) as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
        if parsed.path == "/api/chat":
            result = RUNTIME.chat(str(body.get("message", "")))
            return _json(self, 400 if result.get("error") == "empty_message" else 200, result)
        if parsed.path == "/api/zoeforge/generate":
            job_id = str(body.get("job_id", "zoe-nautical-v1"))
            preflight = _forge_preflight(job_id)
            healthy = set(SKILL_IDS)
            if not preflight.get("ok"):
                healthy.discard("forge")
            receipt = ORCHESTRATOR.execute_skill(
                "forge",
                lambda payload: ZOEFORGE.submit(payload["job_id"]),
                payload={"job_id": job_id},
                granted_permissions={"files.read", "workspace.write", "process.execute"},
                healthy_skills=healthy,
                event_hook=EXECUTION_LEDGER,
            )
            receipt_data = receipt.to_dict() if hasattr(receipt, "to_dict") else receipt
            if receipt_data.get("status") != "succeeded":
                result = {
                    "ok": False,
                    "error": "zoeforge_not_ready" if receipt_data.get("status") == "blocked" else "zoeforge_execution_failed",
                    "preflight": preflight,
                    "execution_receipt": receipt_data,
                }
                return _json(self, 409, result)
            result = dict(receipt_data.get("result_summary") or {})
            result["execution_receipt"] = {key: value for key, value in receipt_data.items() if key != "result_summary"}
            return _json(self, 202 if result.get("ok") else 409, result)
        return _json(self, 404, {"ok": False, "error": "not_found"})

    def _serve_zoeforge_artifact(self, job_id: str, kind: str):
        if kind not in {"glb", "usdz"}:
            return _json(self, 400, {"ok": False, "error": "invalid_artifact_kind"})
        status = ZOEFORGE.status(job_id)
        value = (status.get("artifacts") or {}).get(kind)
        if not value:
            return _json(self, 404, {"ok": False, "error": "artifact_not_ready"})
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = PROJECT_ROOT / candidate
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError:
            return _json(self, 404, {"ok": False, "error": "artifact_missing"})
        runtime_root = ZOEFORGE.runtime_root.resolve()
        if not (resolved == runtime_root or runtime_root in resolved.parents):
            return _json(self, 403, {"ok": False, "error": "forbidden"})
        raw = resolved.read_bytes()
        ctype = "model/gltf-binary" if kind == "glb" else "model/vnd.usdz+zip"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Content-Disposition", f'attachment; filename="Zoe.{kind}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _serve(self, path: Path):
        try:
            resolved = path.resolve(strict=True)
        except FileNotFoundError:
            return _json(self, 404, {"ok": False, "error": "asset_not_found"})
        allowed = (WEB.resolve(), ASSETS.resolve())
        if not any(resolved == root or root in resolved.parents for root in allowed):
            return _json(self, 403, {"ok": False, "error": "forbidden"})
        raw = resolved.read_bytes()
        ctype = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=f"Run the ZoeOS v{VERSION} visual shell")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    httpd = ThreadingHTTPServer((args.host, args.port), ZoeHandler)
    print(f"ZoeOS visual shell: http://{args.host}:{args.port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
