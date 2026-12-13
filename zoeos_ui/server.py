from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import signal
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from Zoeanimation.runner import AnimationRunner
from Zoeanimation.backend_manager import BackendManager
from skills.voicegen.module_runner import ZoeVoiceGenRunner
from skills.voicegen.studio import create_voice_studio_handler
from zoeos_integration import transcription, zoespeech_realtime, zoespeech_keyword
from skills.zoeforge.runner import ZoeForgeRunner
from skills.evolution.service import EvolutionRunner, PERMISSIONS as EVOLUTION_PERMISSIONS, chat_payload as evolution_payload
from skills.evolution.ci_learning import CILearningSync
from skills.surfacecorrect.service import SurfaceCorrectRunner, PERMISSIONS as SURFACE_PERMISSIONS, chat_payload as surface_payload
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession, normalize_chat_text
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.conversation_memory import Memory
from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_integration import experience_memory, reflective_learning, predictive_readiness
from zoeos_integration.chat_upload_store import ChatUploadStore
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry
from zoeos_integration.skill_execution import SkillExecutionError
from zoeos_integration.zoecode_host import OwnerSessionGate, ZoeCodeHost, ZoeCodeHostError
from .runtime import ZoeVisualRuntime
from .live2d_core import CORE_URL, LocalCubismCore

ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = ROOT.parent
WEB = ROOT / "web"
ASSETS = ROOT / "assets"
CUBISM_CORE = LocalCubismCore(PROJECT_ROOT)
RUNTIME = ZoeVisualRuntime()
ZOEFORGE = ZoeForgeRunner()
VOICEGEN = ZoeVoiceGenRunner(PROJECT_ROOT / ".zoeos_runtime" / "voicegen")
SURFACECORRECT = SurfaceCorrectRunner(PROJECT_ROOT / ".zoeos_runtime" / "surfacecorrect")
CHAT_UPLOADS = ChatUploadStore(PROJECT_ROOT / ".zoeos_runtime" / "chat_uploads")
def _animation_environment() -> dict:
    config = PROJECT_ROOT / ".zoeos_runtime" / "animation" / "backend.json"
    env = dict(os.environ)
    if not env.get("ZOEANIMATION_COMFYUI_URL") and config.is_file():
        try:
            settings = json.loads(config.read_text(encoding="utf-8"))
            if isinstance(settings.get("comfyui_url"), str):
                env["ZOEANIMATION_COMFYUI_URL"] = settings["comfyui_url"]
        except (OSError, ValueError, TypeError):
            pass
    return env


ANIMATION = AnimationRunner(PROJECT_ROOT / ".zoeos_runtime", env=_animation_environment(), uploads_root=CHAT_UPLOADS.root)


def _refresh_animation_backend() -> None:
    """Connect a completed in-app installation without restarting the shell."""
    ANIMATION.env = _animation_environment()
    ANIMATION.backend_url = ANIMATION.env.get("ZOEANIMATION_COMFYUI_URL", "").strip().rstrip("/")


ANIMATION_BACKEND = BackendManager(PROJECT_ROOT, on_configured=_refresh_animation_backend)
SKILL_REGISTRY, SKILL_IDS = SkillRegistry.discover(PROJECT_ROOT / "skills")


def _env_true(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


# Conversation memory is owner-only and opt-in. Persistent history is not
# supplied to the cognitive transport unless separately enabled by the host.
if _env_true('ZOEOS_CONVERSATION_MEMORY', False):
    RUNTIME.memory = Memory(os.getenv('ZOEOS_MEMORY_ROOT', '~/.local/share/zoeos/memory'),
                            auto_permanent=_env_true('ZOEOS_MEMORY_AUTO_PERMANENT', False))
    RUNTIME.memory_model_context = _env_true('ZOEOS_MEMORY_MODEL_CONTEXT', False)
    if _env_true('ZOEOS_UNIFIED_MEMORY', False):
        from zoeos_integration.memory_controller import MemoryController
        from zoeos_integration.memory_backend import configured_encoder
        encoder, RUNTIME.memory_semantic_status = configured_encoder(os.getenv("ZOEOS_MEMORY_ONNX_DIR"))
        RUNTIME.memory_controller = MemoryController(RUNTIME.memory, encoder)

# Explicit trusted-host opt-in. Never admit Chronicle writes from chat text.
# Failed replay leaves the current avatar untouched and aborts startup.
if _env_true("ZOEOS_CHARACTER_CONTINUITY", False):
    RUNTIME.load_character_continuity(PROJECT_ROOT)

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


def _animation_payload(message: str, attachments: list[dict] | None = None) -> dict:
    items = attachments or []
    images = [item for item in items if item.get("category") == "image"]
    if items and (len(images) != 1 or len(items) != 1):
        raise ValueError("Attach one source image for Wan image-to-video; video and document inputs are for chat analysis.")
    prompt = re.sub(r"^/skill\s+animation\s*", "", message, flags=re.I).strip()
    return {
        "prompt": prompt,
        "operation": "image_to_video" if images else "text_to_video",
        **({"source_image": images[0]} if images else {}),
    }


def _animation_execute(payload: dict) -> dict:
    result = ANIMATION.execute(payload)
    if not result.get("ok"):
        # Retain the backend job ID and status across the orchestrator, while
        # excluding artifact paths/URLs from every unsuccessful outcome.
        summary = {key: result[key] for key in ("ok", "status", "error", "message", "prompt_id", "backend", "profile_id", "blockers") if key in result}
        summary["ok"] = False
        pending = result.get("status") == "pending" and isinstance(result.get("prompt_id"), str) and bool(result["prompt_id"])
        if pending:
            summary["can_resubmit"] = False
        raise SkillExecutionError(result.get("message") or result.get("error") or "animation_execution_failed",
                                  result_summary=summary, pending=pending)
    # Local paths stay in the trusted host; the browser receives an artifact ID.
    result.pop("artifact_path", None)
    artifact_id = result["artifact_id"]
    result["video_url"] = f"/api/animation/artifact?artifact_id={artifact_id}"
    return result


def _experience_status() -> dict:
    return experience_memory.summarize(EXECUTION_LEDGER.read(), SKILL_IDS)


def _predictive_status(skill: str) -> dict:
    try:
        history = _experience_status()
    except Exception:
        history = None
    return predictive_readiness.inspect_binding(COGNITIVE, skill, history)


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
        "animation": SkillBinding(
            executor=_animation_execute,
            permissions=frozenset({"files.read", "models.use", "workspace.write"}),
            health=lambda: bool(ANIMATION.health().get("generation_ready")),
            payload_builder=_animation_payload,
            attachment_payload_builder=_animation_payload,
        ),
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
    attachment_resolver=CHAT_UPLOADS.resolve,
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
        if parsed.path == "/api/live2d/core/status":
            return _json(self, 200, CUBISM_CORE.status())
        if parsed.path == CORE_URL:
            raw, error = CUBISM_CORE.read()
            if raw is None:
                return _json(self, 503, {"available": False, "error": error})
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path == "/api/chat/attachments" or parsed.path.startswith("/api/animation/"):
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
        if parsed.path == "/api/chat/attachments":
            try:
                item = CHAT_UPLOADS.get(query.get("attachment_id", [""])[0])
            except ValueError:
                return _json(self, 404, {"ok": False, "error": "attachment_not_found"})
            return self._serve_private_file(Path(item["path"]), item["content_type"], item["filename"], inline=item["kind"] in {"image", "video", "audio"})
        if parsed.path == "/api/animation/health":
            report = ANIMATION.health()
            return _json(self, 200 if report.get("generation_ready") else 503, report)
        if parsed.path == "/api/animation/setup":
            report = ANIMATION_BACKEND.status()
            report["health"] = ANIMATION.health()
            return _json(self, 200, report)
        if parsed.path == "/api/animation/artifact":
            path = ANIMATION.artifact_path(query.get("artifact_id", [""])[0])
            if path is None:
                return _json(self, 404, {"ok": False, "error": "animation_artifact_not_found"})
            return self._serve_private_file(path, "video/mp4", "Zoe-animation.mp4", inline=True)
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
            if RUNTIME.has_private_context() and not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            return _json(self, 200, RUNTIME.snapshot())
        if parsed.path == "/api/avatar/capabilities":
            return _json(self, 200, {"ok": True, **RUNTIME.avatar.capabilities()})
        if parsed.path == "/api/cognitive/health":
            result = COGNITIVE.health()
            result["execution_learning"] = _learning_status()
            result["voice_output"] = VOICEGEN.health()
            return _json(self, 200, result)
        if parsed.path == "/api/cognitive/preflight":
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            if set(query) != {"skill"} or len(query["skill"]) != 1 or query["skill"][0] not in SKILL_IDS:
                return _json(self, 400, {"ok": False, "error": "registered_skill_required"})
            return _json(self, 200, {"ok": True, **_predictive_status(query["skill"][0])})
        if parsed.path in {"/api/cognitive/reflection", "/api/cognitive/reflection/compare"}:
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            if parsed.path.endswith("/compare"):
                if set(query) != {"skill", "change_at"} or any(len(v)!=1 for v in query.values()):
                    return _json(self, 400, {"ok": False, "error": "expected_skill_and_change_at"})
                skill, change_at = query["skill"][0], query["change_at"][0]
                if skill not in SKILL_IDS:
                    return _json(self, 400, {"ok": False, "error": "unknown_skill"})
                try:
                    experience_memory.timestamp(change_at)
                except (ValueError, OverflowError, OSError):
                    return _json(self, 400, {"ok": False, "error": "invalid_change_timestamp"})
                try:
                    result = reflective_learning.compare(EXECUTION_LEDGER.read(), skill, change_at)
                    return _json(self, 200, {"ok": True, **result, "change_timestamp_source": "owner_supplied_unverified"})
                except Exception:
                    return _json(self, 503, {"ok": False, "error": "reflection_unavailable"})
            try:
                return _json(self, 200, {"ok": True, **reflective_learning.reflection(_experience_status())})
            except Exception:
                return _json(self, 503, {"ok": False, "error": "reflection_unavailable"})
        if parsed.path == "/api/cognitive/experience":
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            try:
                return _json(self, 200, {"ok": True, **_experience_status()})
            except Exception:
                return _json(self, 503, {"ok": False, "error": "experience_unavailable"})
        if parsed.path == "/api/cognitive/learning":
            result = _learning_status()
            return _json(self, 200 if result.get("ok") else 409, result)
        if parsed.path == "/api/health":
            return _json(self, 200, {"ok": True, "service": "zoeos-ui", "version": VERSION})
        if parsed.path == "/api/voice/wake/health":
            return _json(self, 200, zoespeech_keyword.configuration())
        if parsed.path == "/api/voice/transcription/health":
            return _json(self, 200, {**transcription.configuration(), "cloud_live": zoespeech_realtime.configured(), "cloud_live_requested": zoespeech_realtime.requested()})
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
        if parsed.path.startswith("/api/voice/wake/"):
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            action = parsed.path.rsplit("/", 1)[-1]
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Transfer-Encoding") or parsed.query or length < 0 or length > 10240:
                    return _json(self, 400, {"ok": False, "error": "invalid_wake_request"})
                if action != "append" and length:
                    return _json(self, 400, {"ok": False, "error": "unexpected_wake_body"})
                sid = self.headers.get("X-ZoeSpeech-Wake", "")
                if action == "start":
                    result = zoespeech_keyword.start()
                elif action == "append":
                    if self.headers.get("Content-Type") != "application/octet-stream":
                        return _json(self, 415, {"ok": False, "error": "wake_pcm_required"})
                    audio = self.rfile.read(length)
                    if len(audio) != length:
                        return _json(self, 400, {"ok": False, "error": "incomplete_audio"})
                    result = zoespeech_keyword.append(sid, int(self.headers.get("X-ZoeSpeech-Sequence", "-1")), audio)
                elif action == "cancel":
                    result = zoespeech_keyword.cancel(sid)
                else:
                    return _json(self, 404, {"ok": False, "error": "unknown_wake_action"})
                return _json(self, 200, result)
            except ValueError:
                return _json(self, 400, {"ok": False, "error": "invalid_wake_request"})
            except zoespeech_keyword.WakeError as exc:
                return _json(self, 409, {"ok": False, "error": str(exc)})
        if parsed.path.startswith("/api/voice/live/cloud/"):
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            try:
                if parsed.query or self.headers.get("Transfer-Encoding") or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                    raise ValueError("invalid_content_type")
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 70_000:
                    raise ValueError("invalid_body_size")
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError("incomplete_live_request")
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise ValueError("invalid_body")
                operation = parsed.path.rsplit("/", 1)[-1]
                if operation not in {"start", "append", "poll", "commit", "cancel"}:
                    return _json(self, 404, {"ok": False, "error": "unknown_live_operation"})
                return _json(self, 200, zoespeech_realtime.action(operation, body))
            except (ValueError, UnicodeError):
                return _json(self, 400, {"ok": False, "error": "invalid_live_request"})
            except transcription.TranscriptionError as exc:
                return _json(self, exc.status, {"ok": False, "error": exc.code})
        if parsed.path == "/api/voice/live/local":
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            config = transcription.configuration()
            if config.get("provider") != "zoespeech_local" or not config.get("configured"):
                return _json(self, 503, {"ok": False, "error": "local_live_not_configured"})
            if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Type") != "audio/wav":
                return _json(self, 415, {"ok": False, "error": "live_pcm_wav_required"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if not 44 < length <= 1_600_044:
                return _json(self, 400, {"ok": False, "error": "invalid_live_window_size"})
            audio = self.rfile.read(length)
            if len(audio) != length:
                return _json(self, 400, {"ok": False, "error": "incomplete_audio"})
            try:
                context = self.headers.get("X-ZoeSpeech-Context", "")
                if context not in ("", "vocabulary"):
                    return _json(self, 400, {"ok": False, "error": "invalid_speech_context"})
                if context == "vocabulary":
                    terms = ()
                    if (RUNTIME.memory is not None and _env_true("ZOEOS_SPEECH_LEARNED_VOCABULARY", False)
                            and config.get("vocabulary_context_available") is True):
                        try:
                            terms = RUNTIME.memory.speech_vocabulary()
                        except (OSError,ValueError):
                            terms = ()  # Never use unverifiable or unavailable vocabulary.
                    return _json(self, 200, transcription.transcribe_local_window(audio, vocabulary_context=True, learned_terms=terms))
                return _json(self, 200, transcription.transcribe_local_window(audio))
            except transcription.TranscriptionError as exc:
                return _json(self, exc.status, {"ok": False, "error": exc.code})
        if parsed.path == "/api/voice/transcribe":
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            if not transcription.configuration()["configured"]:
                return _json(self, 503, {"ok": False, "error": "transcription_not_configured"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return _json(self, 400, {"ok": False, "error": "invalid_content_length"})
            if length <= 0 or length > transcription.MAX_AUDIO_BYTES:
                return _json(self, 413 if length > 0 else 400,
                             {"ok": False, "error": "audio_too_large" if length > 0 else "empty_audio"})
            if self.headers.get("Transfer-Encoding"):
                return _json(self, 400, {"ok": False, "error": "transfer_encoding_not_supported"})
            try:
                audio = self.rfile.read(length)
                if len(audio) != length:
                    return _json(self, 400, {"ok": False, "error": "incomplete_audio"})
                result = transcription.transcribe(audio, self.headers.get("Content-Type", ""))
                return _json(self, 200, result)
            except transcription.TranscriptionError as exc:
                return _json(self, exc.status, {"ok": False, "error": exc.code})
        if parsed.path == "/api/chat/attachments" or parsed.path.startswith("/api/animation/"):
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
        if parsed.path == "/api/chat/attachments":
            try:
                raw_length = self.headers.get("Content-Length")
                if raw_length is None:
                    return _json(self, 411, {"ok": False, "error": "content_length_required"})
                length = int(raw_length)
                item = CHAT_UPLOADS.upload(
                    self.rfile, length,
                    parse_qs(parsed.query).get("filename", ["attachment.bin"])[0],
                    self.headers.get("Content-Type", "application/octet-stream"),
                )
                return _json(self, 201, {"ok": True, "attachment": item})
            except ValueError as exc:
                return _json(self, 413 if str(exc) == "attachment_too_large" else 400, {"ok": False, "error": str(exc)})
            except OSError:
                return _json(self, 500, {"ok": False, "error": "attachment_storage_failed"})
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

        if parsed.path in {"/api/animation/setup/install", "/api/animation/setup/start"}:
            if body or parsed.query:
                return _json(self, 400, {"ok": False, "error": "setup_options_not_supported",
                                         "message": "Video setup uses ZoeOS's managed installation settings."})
            result = (ANIMATION_BACKEND.install() if parsed.path.endswith("/install")
                      else ANIMATION_BACKEND.start())
            return _json(self, 202 if result.get("accepted") else 409, result)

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
        if parsed.path == "/api/chat/cancel":
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            from zoeos_integration.chat_lifecycle import valid_request_id
            if parsed.query or not isinstance(body,dict) or set(body)!={"request_id"} or not valid_request_id(body["request_id"]):
                return _json(self, 400, {"ok": False, "error": "invalid_request_id"})
            result = RUNTIME.cancel_chat(body["request_id"], owner_authorized=True)
            return _json(self, 202 if result["ok"] else 409, result)
        if parsed.path == "/api/chat":
            message = str(body.get("message", ""))
            attachment_ids = body.get("attachment_ids", [])
            if re.match(r"^\s*/preflight(?:\s|$)", message, re.I):
                if not self._coding_authorized():
                    return _json(self, 401, {"ok": False, "error": "owner_session_required"})
                match = re.fullmatch(r"\s*/preflight\s+([a-zA-Z0-9_.-]{1,64})\s*", message, re.I)
                if attachment_ids or not match or match[1] not in SKILL_IDS:
                    return _json(self, 400, {"ok": False, "message": "Use /preflight SKILL with a registered skill and no attachments.", "memory_command": True})
                report = _predictive_status(match[1])
                lines = ["Current preflight: " + ("ready" if report["current_preflight_ready"] else "blocked") + " (not execution authorization)."]
                if report["historical_problem_fraction"] is not None:
                    lines.append(f"Last 30 days: {report['problem_attempts']} of {report['closed_attempts']} closed attempts failed or were blocked. This is not a forecast probability.")
                else:
                    lines.append("Insufficient reliable historical evidence for an estimated problem fraction.")
                lines.extend("- " + item["action"] for item in report["suggested_checks"])
                return _json(self, 200, {"ok": True, "message": "\n".join(lines), "preflight": report,
                                         "memory_command": True})

            if attachment_ids or RUNTIME.has_attachment_context() or COGNITIVE._detect_skill(normalize_chat_text(message)) == "animation":
                if not self._coding_authorized():
                    return _json(self, 401, {"ok": False, "error": "owner_session_required", "message": "Open ZoeOS using its owner-session launch link to upload files or generate videos."})
            try:
                attachments = CHAT_UPLOADS.resolve(attachment_ids)
            except ValueError as exc:
                return _json(self, 400, {"ok": False, "error": str(exc), "message": "That attachment is unavailable. Attach it again before sending."})
            if COGNITIVE._detect_skill(normalize_chat_text(message)) == "evolution" and not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required", "message": "Open ZoeOS using its owner-session launch link to access Evolution's recorded history."})
            if COGNITIVE._detect_skill(normalize_chat_text(message)) == "surfacecorrect" and not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required", "message": "Open ZoeOS using its owner-session launch link to access local images with ZoeSurfaceCorrect."})
            owner_authorized = self._coding_authorized()
            kwargs = {"attachments": attachments, "owner_authorized": owner_authorized}
            request_id = body.get("request_id")
            if request_id is not None:
                from zoeos_integration.chat_lifecycle import valid_request_id
                if not valid_request_id(request_id):
                    return _json(self, 400, {"ok":False,"error":"invalid_request_id"})
                if owner_authorized:
                    kwargs["request_id"] = request_id
            if owner_authorized and not attachments and _env_true("ZOEOS_SPEECH_PROSODY_MODEL_CONTEXT", False):
                from zoeos_integration import zoespeech_prosody
                if zoespeech_prosody.enabled():
                    descriptor = zoespeech_prosody.validated(body.get("speech_prosody"))
                    if descriptor is not None:
                        kwargs["speech_prosody"] = descriptor
            if owner_authorized and not attachments and _env_true('ZOEOS_EXPERIENCE_MODEL_CONTEXT', False):
                try:
                    kwargs['experience_context'] = experience_memory.hints(_experience_status())
                except Exception:
                    pass  # Failed integrity/read must never create synthetic experience.
            result = RUNTIME.chat(message, **kwargs)
            if result.get("error") == "owner_session_required":
                return _json(self, 401, result)
            if result.get("skill_id") == "animation" and not result.get("ok"):
                report = ANIMATION.health()
                result.setdefault("metadata", {})["animation_health"] = report
                if (result.get("execution_receipt") or {}).get("status") == "blocked":
                    result["message"] = report.get("message") or result["message"]
            return _json(self, 400 if result.get("error") == "empty_message" else 200, result)
        if parsed.path == "/api/chat/attachments/remove":
            if not self._coding_authorized():
                return _json(self, 401, {"ok": False, "error": "owner_session_required"})
            try:
                return _json(self, 200, {"ok": True, "removed": CHAT_UPLOADS.remove(body.get("attachment_id"))})
            except ValueError as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
        if parsed.path == "/api/animation/generate":
            try:
                payload = _animation_payload(str(body.get("prompt", "")), CHAT_UPLOADS.resolve(body.get("attachment_ids", [])))
                for key in ("width", "height", "frames", "fps", "seed", "negative_prompt"):
                    if key in body:
                        payload[key] = body[key]
                receipt = ORCHESTRATOR.execute_skill(
                    "animation", _animation_execute, payload=payload,
                    granted_permissions={"files.read", "models.use", "workspace.write"},
                    healthy_skills={"animation"} if ANIMATION.health().get("generation_ready") else set(),
                    event_hook=EXECUTION_LEDGER,
                )
                receipt = receipt.to_dict() if hasattr(receipt, "to_dict") else dict(receipt)
                status = receipt["status"]
                summary = receipt.get("result_summary") or {}
                return _json(self, 200 if status == "succeeded" else 202 if status == "pending" else 503,
                             {"ok": status == "succeeded", "status": status,
                              **({"prompt_id": summary["prompt_id"]} if summary.get("prompt_id") else {}),
                              **({"message": summary["message"]} if summary.get("message") else {}),
                              "execution_receipt": receipt})
            except ValueError as exc:
                return _json(self, 400, {"ok": False, "error": str(exc)})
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
            if body.get("mouth_envelope") is True:
                from zoeos_integration.speech_mouth_envelope import optional_envelope
                result["mouth_envelope"] = optional_envelope(VOICEGEN, artifact_id)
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

    def _serve_private_file(self, path: Path, content_type: str, filename: str, *, inline: bool = False):
        size = path.stat().st_size
        start, end = 0, size - 1
        range_header = self.headers.get("Range")
        status = 200
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
            if not match or not any(match.groups()):
                return _json(self, 416, {"ok": False, "error": "invalid_range"})
            left, right = match.groups()
            if left:
                start = int(left)
                end = min(int(right), end) if right else end
            else:
                start = max(0, size - int(right))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Disposition", ("inline" if inline else "attachment") + '; filename="' + filename.encode("ascii", "replace").decode().replace('"', '_') + '"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "sandbox; default-src 'none'")
        self.end_headers()
        with path.open("rb") as stream:
            stream.seek(start)
            remaining = end - start + 1
            while remaining:
                block = stream.read(min(remaining, 1024 * 1024))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)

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
    parser.add_argument("--parent-lease", action="store_true",
                        help="Stop when the native app closes its stdin lifetime pipe")
    args = parser.parse_args(argv)
    from zoeos_integration.research_asr_shutdown import shutdown_application
    stopping = threading.Event()
    previous_sigterm = None
    closers = [ANIMATION_BACKEND.close, EVOLUTION_CI.close]
    try:
        handler, voice_studio = create_voice_studio_handler(ZoeHandler, VOICEGEN, RUNTIME)
        closers.append(voice_studio.close)
        httpd = ThreadingHTTPServer((args.host, args.port), handler)
        closers.insert(2, httpd.server_close)
        port = httpd.server_port
        print(f"ZoeOS visual shell: http://{args.host}:{port}")
        print(f"ZoeCode owner session: http://127.0.0.1:{port}/session/{OWNER_SESSION.token}")
        if threading.current_thread() is threading.main_thread():
            previous_sigterm = signal.getsignal(signal.SIGTERM)

            def stop_server(_signum, _frame):
                # Native app stop/restart sends SIGTERM. Unwind serve_forever so
                # owned installer/backend processes get the same cleanup as Ctrl-C.
                if stopping.is_set():
                    return
                stopping.set()
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                raise KeyboardInterrupt

            signal.signal(signal.SIGTERM, stop_server)
        EVOLUTION_CI.start()
        if args.parent_lease:
            def watch_parent():
                try:
                    while not stopping.is_set() and os.read(0, 1):
                        pass
                except OSError:
                    pass
                if not stopping.is_set():
                    os.kill(os.getpid(), signal.SIGTERM)

            threading.Thread(target=watch_parent, name="zoeos-native-parent", daemon=True).start()
        ANIMATION_BACKEND.autostart()
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stopping.set()
        try:
            shutdown_application(RUNTIME, *closers)
        finally:
            if previous_sigterm is not None:
                signal.signal(signal.SIGTERM, previous_sigterm)


if __name__ == "__main__":
    main()
