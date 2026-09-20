from __future__ import annotations

import argparse
import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from skills.voicegen.module_runner import ZoeVoiceGenRunner
from skills.voicegen.studio import create_voice_studio_handler
from skills.zoeforge.runner import ZoeForgeRunner
from skills.evolution.service import EvolutionRunner, PERMISSIONS as EVOLUTION_PERMISSIONS, chat_payload as evolution_payload
from skills.evolution.ci_learning import CILearningSync
from skills.surfacecorrect.service import SurfaceCorrectRunner, PERMISSIONS as SURFACE_PERMISSIONS, chat_payload as surface_payload
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession, normalize_chat_text
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry
from zoeos_integration.zoecode_host import OwnerSessionGate, ZoeCodeHost, ZoeCodeHostError
from .runtime import ZoeVisualRuntime

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
WEB = ROOT / "web"
ASSETS = ROOT / "assets"
RUNTIME = ZoeVisualRuntime()
ZOEFORGE = ZoeForgeRunner()
VOICEGEN = ZoeVoiceGenRunner(PROJECT_ROOT / ".zoeos_runtime" / "voicegen")
SURFACECORRECT = SurfaceCorrectRunner(PROJECT_ROOT / ".zoeos_runtime" / "surfacecorrect")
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
EVOLUTION_CI = CILearningSync(PROJECT_ROOT, token=os.getenv("ZOEOS_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN"))
EVOLUTION = EvolutionRunner(
    PROJECT_ROOT, execution_path=LEDGER_PATH, ci_sync=EVOLUTION_CI,
    outcome_path=os.getenv("ZOEOS_EVOLUTION_OUTCOMES") or None,
)
ZOECODE = ZoeCodeHost(PROJECT_ROOT)
OWNER_SESSION = OwnerSessionGate()


def _forge_preflight(job_id: str = "zoe-nautical-v1") -> dict:
    return ZOEFORGE.preflight(job_id)


def _forge_healthy() -> bool:
    return bool(_forge_preflight().get("ok"))


def _forge_payload(_message: str) -> dict:
    return {"job_id": "zoe-nautical-v1"}


def _voice_healthy() -> bool:
    report = VOICEGEN.health()
    if not report.get("ok"):
        return False
    operations = report.get("operations") or {}
    return any(bool((operations.get(op) or {}).get("ready")) for op in ("native_tts", "quick_clone_tts", "voice_isolation", "voice_conversion")) or not operations


def _strip_voice_prefix(message: str) -> str:
    clean = " ".join(str(message or "").strip().split())
    low = clean.lower()
    prefixes = (
        "/skill voice ",
        "text to speech:",
        "text-to-speech:",
        "tts:",
        "speak:",
        "say:",
    )
    for prefix in prefixes:
        if low.startswith(prefix):
            return clean[len(prefix):].strip().strip('"“”')
    if low.startswith("say "):
        return clean[4:].strip().strip('"“”')
    if low.startswith("speak "):
        return clean[6:].strip().strip('"“”')
    return clean


def _voice_payload(message: str) -> dict:
    low = str(message or "").lower()
    if "voice conversion" in low or "convert voice" in low or "voice-convert" in low:
        return {"operation": "voice_conversion", "message": message}
    if "voice isolation" in low or "isolate vocal" in low or "isolate voice" in low:
        return {"operation": "voice_isolation", "message": message}
    if "quick clone" in low or "clone voice" in low:
        return {
            "operation": "quick_clone_tts",
            "text": _strip_voice_prefix(message),
            "reference_audio": None,
        }
    return {
        "operation": "native_tts",
        "text": _strip_voice_prefix(message),
    }


def _voice_execute(payload: dict) -> dict:
    operation = str((payload or {}).get("operation") or "native_tts")
    if operation == "native_tts":
        return VOICEGEN.synthesize(str(payload.get("text") or ""), mode="native_tts")
    if operation == "quick_clone_tts":
        return VOICEGEN.synthesize(
            str(payload.get("text") or ""),
            mode="quick_clone_tts",
            reference_audio=payload.get("reference_audio"),
        )
    if operation == "voice_isolation":
        return VOICEGEN.isolate(
            payload.get("source_audio"),
            target_reference=payload.get("target_reference"),
            mode=payload.get("mode", "auto"),
        )
    if operation == "voice_conversion":
        return VOICEGEN.convert(
            payload.get("source_audio"),
            target_reference=payload.get("target_reference"),
            pitch_shift=payload.get("pitch_shift", 0.0),
            formant_shift=payload.get("formant_shift", 0.0),
            retrieval_strength=payload.get("retrieval_strength", 0.0),
        )
    raise RuntimeError(f"voice_operation_not_connected:{operation}")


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
            "summary": None if False else EXECUTION_LEDGER.summarize(),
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
        "evolution": SkillBinding(
            executor=EVOLUTION.execute,
            permissions=EVOLUTION_PERMISSIONS,
            payload_builder=evolution_payload,
        ),
        "surfacecorrect": SkillBinding(
            executor=SURFACECORRECT.execute,
            permissions=SURFACE_PERMISSIONS,
            payload_builder=surface_payload,
        ),
        "forge": SkillBinding(
            executor=lambda payload: ZOEFORGE.submit(payload.get("job_id", "zoe-nautical-v1")),
            permissions=frozenset({"files.read", "workspace.write", "process.execute"}),
            health=_forge_healthy,
            payload_builder=_forge_payload,
        ),
        "voice": SkillBinding(
            executor=_voice_execute,
            permissions=frozenset({"files.read", "models.use"}),
            health=_voice_healthy,
            payload_builder=_voice_payload,
        ),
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

    def _coding_authorized(self) -> bool:
        return OWNER_SESSION.authorize(
            client_host=str(self.client_address[0]),
            host_header=str(self.headers.get("Host", "")),
            server_port=int(self.server.server_port),
            token=OWNER_SESSION.token_from_headers(self.headers),
            origin=str(self.headers.get("Origin", "")),
        )

    def _coding_error(self, exc: Exception):
        error_name = exc.__class__.__name__
        safe = isinstance(exc, ZoeCodeHostError) or error_name in {
            "CodingPreviewError", "CodingRepositoryError", "CodingSchemaError"
        }
        if not safe:
            return _json(self, 500, {"ok": False, "error": "zoecode_internal_error"})
        message = str(exc) if str(exc) else error_name
        unavailable = message.startswith("local_model_")
        return _json(self, 503 if unavailable else 400, {"ok": False, "error": message})

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/evolution/health":
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            return _json(self, 200, EVOLUTION.health())
        if parsed.path.startswith("/api/surfacecorrect/") and not self._coding_authorized():
            return _json(self, 401, {"ok": False, "error": "owner_session_required"})
        if parsed.path == "/api/surfacecorrect/health":
            return _json(self, 200, SURFACECORRECT.health())
        if parsed.path == "/api/surfacecorrect/artifact":
            artifact_id = str(query.get("artifact_id", [""])[0])
            kind = str(query.get("kind", ["image"])[0])
            path = SURFACECORRECT.artifact_path(artifact_id, kind)
            if path is None:
                return _json(self, 404, {"ok": False, "error": "surfacecorrect_artifact_not_found"})
            raw = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if kind == "image" else "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path == "/session/" + OWNER_SESSION.token:
            if (
                not OWNER_SESSION._is_loopback(str(self.client_address[0]))
                or not OWNER_SESSION._host_is_loopback(
                    str(self.headers.get("Host", "")), int(self.server.server_port)
                )
            ):
                return _json(self, 403, {"ok": False, "error": "loopback_owner_session_required"})
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header(
                "Set-Cookie",
                f"{OWNER_SESSION.cookie_name}={OWNER_SESSION.token}; Path=/; HttpOnly; SameSite=Strict",
            )
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        if parsed.path.startswith("/api/coding/") and not self._coding_authorized():
            return _json(self, 401, {"ok": False, "error": "owner_session_required"})
        if parsed.path == "/api/coding/health":
            result = ZOECODE.health(probe_model=True)
            return _json(self, 200 if result.get("model", {}).get("ok") else 503, result)
        if parsed.path == "/api/state":
            return _json(self, 200, RUNTIME.snapshot())
        if parsed.path == "/api/avatar/capabilities":
            return _json(self, 200, {"ok": True, **RUNTIME.avatar.capabilities()})
        if parsed.path == "/api/cognitive/health":
            result = COGNITIVE.health()
            result["execution_learning"] = _learning_status()
            result["voice_output"] = VOICEGEN.health()
            return _json(self, 200, result)
        if parsed.path == "/api/cognitive/learning":
            result = _learning_status()
            return _json(self, 200 if result.get("ok") else 409, result)
        if parsed.path == "/api/health":
            return _json(self, 200, {"ok": True, "service": "zoeos-ui", "version": VERSION})
        if parsed.path == "/api/voice/health":
            result = VOICEGEN.health()
            return _json(self, 200 if result.get("ok") else 503, result)
        if parsed.path == "/api/voice/audio":
            artifact_id = str(query.get("artifact_id", [""])[0])
            return self._serve_voice_audio(artifact_id)
        if parsed.path == "/api/voice/provenance":
            artifact_id = str(query.get("artifact_id", [""])[0])
            return self._serve_voice_provenance(artifact_id)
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
        if parsed.path.startswith("/api/coding/") and not self._coding_authorized():
            return _json(self, 401, {"ok": False, "error": "owner_session_required"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 1_000_000:
                return _json(self, 413, {"ok": False, "error": "request_body_too_large"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("request_body_must_be_object")
        except (ValueError, json.JSONDecodeError):
            return _json(self, 400, {"ok": False, "error": "invalid_json"})

        if parsed.path == "/api/coding/preview":
            try:
                prompt = str(body.get("prompt", ""))
                declared_paths = body.get("declared_paths")
                if declared_paths is not None and not isinstance(declared_paths, list):
                    raise ZoeCodeHostError("declared_paths_must_be_array")
                return _json(self, 200, ZOECODE.preview(prompt, declared_paths=declared_paths))
            except Exception as exc:
                return self._coding_error(exc)
        if parsed.path == "/api/coding/apply":
            try:
                result = ZOECODE.apply(
                    str(body.get("request_id", "")), confirmed=body.get("confirmed") is True
                )
                return _json(self, 200 if result.get("ok") else 409, result)
            except Exception as exc:
                return self._coding_error(exc)
        if parsed.path == "/api/avatar/event":
            event_type = str(body.pop("event_type", "")).strip()
            if not event_type:
                return _json(self, 400, {"ok": False, "error": "event_type_required"})
            try:
                return _json(self, 200, RUNTIME.event(event_type, **body))
            except (TypeError, ValueError) as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
        if parsed.path == "/api/chat":
            message = str(body.get("message", ""))
            if COGNITIVE._detect_skill(normalize_chat_text(message)) == "evolution" and not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required", "message": "Open ZoeOS using its owner-session launch link to access Evolution's recorded history."})
            if COGNITIVE._detect_skill(normalize_chat_text(message)) == "surfacecorrect" and not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required", "message": "Open ZoeOS using its owner-session launch link to access local images with ZoeSurfaceCorrect."})
            result = RUNTIME.chat(message)
            return _json(self, 400 if result.get("error") == "empty_message" else 200, result)
        if parsed.path == "/api/voice/isolate":
            try:
                result = VOICEGEN.isolate(
                    body.get("source_audio"),
                    target_reference=body.get("target_reference"),
                    mode=str(body.get("mode", "auto")),
                    target_backend=body.get("target_backend"),
                    target_threshold=body.get("target_threshold"),
                    keep_intermediates=body.get("keep_intermediates"),
                )
            except ValueError as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
            except RuntimeError as exc:
                return _json(self, 503, {"ok": False, "error": str(exc)})
            artifact_id = result["artifact_id"]
            result["audio_url"] = f"/api/voice/audio?artifact_id={artifact_id}"
            result["provenance_url"] = f"/api/voice/provenance?artifact_id={artifact_id}"
            return _json(self, 200, result)
        if parsed.path == "/api/voice/convert":
            try:
                result = VOICEGEN.convert(
                    body.get("source_audio"),
                    target_reference=body.get("target_reference"),
                    pitch_shift=body.get("pitch_shift", 0.0),
                    formant_shift=body.get("formant_shift", 0.0),
                    retrieval_strength=body.get("retrieval_strength", 0.0),
                    content_backend=body.get("content_backend"),
                    pitch_backend=body.get("pitch_backend"),
                    vocoder_backend=body.get("vocoder_backend"),
                )
            except ValueError as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
            except RuntimeError as exc:
                return _json(self, 503, {"ok": False, "error": str(exc)})
            artifact_id = result["artifact_id"]
            result["audio_url"] = f"/api/voice/audio?artifact_id={artifact_id}"
            result["provenance_url"] = f"/api/voice/provenance?artifact_id={artifact_id}"
            return _json(self, 200, result)
        if parsed.path == "/api/voice/tts":
            text = str(body.get("text", ""))
            mode = str(body.get("mode", "native_tts"))
            if mode != "native_tts":
                return _json(self, 400, {"ok": False, "error": "browser_voice_api_native_tts_only"})
            try:
                result = VOICEGEN.synthesize(
                    text,
                    mode="native_tts",
                    mark_synthetic=body.get("mark_synthetic") if "mark_synthetic" in body else None,
                )
            except ValueError as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
            except RuntimeError as exc:
                return _json(self, 503, {"ok": False, "error": str(exc), "fallback": "browser_tts"})
            artifact_id = result["artifact_id"]
            result["audio_url"] = f"/api/voice/audio?artifact_id={artifact_id}"
            result["provenance_url"] = f"/api/voice/provenance?artifact_id={artifact_id}"
            return _json(self, 200, result)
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

    def _serve_voice_audio(self, artifact_id: str):
        path = VOICEGEN.artifact_path(artifact_id)
        if path is None:
            return _json(self, 404, {"ok": False, "error": "voice_artifact_not_found"})
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _serve_voice_provenance(self, artifact_id: str):
        path = VOICEGEN.provenance_path(artifact_id)
        if path is None:
            return _json(self, 404, {"ok": False, "error": "voice_provenance_not_found"})
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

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
    handler, voice_studio = create_voice_studio_handler(ZoeHandler, VOICEGEN, RUNTIME)
    httpd = ThreadingHTTPServer((args.host, args.port), handler)
    port = httpd.server_port
    print(f"ZoeOS visual shell: http://{args.host}:{port}")
    print(f"ZoeCode owner session: http://127.0.0.1:{port}/session/{OWNER_SESSION.token}")
    EVOLUTION_CI.start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        EVOLUTION_CI.close()
        httpd.server_close()
        voice_studio.close()


if __name__ == "__main__":
    main()
