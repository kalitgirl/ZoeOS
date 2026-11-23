"""Same-origin HTTP adapter composed with the existing ZoeOS request handler."""
from __future__ import annotations

import hmac
import json
import subprocess
import zipfile
import mimetypes
import os
from pathlib import Path
import re
import secrets
from urllib.parse import parse_qs, urlparse

from .store import identifier, digest, atomic_json

PREFIX = "/api/voice/studio/"


def make_handler(base, studio, runtime, project_root: Path):
    token = secrets.token_urlsafe(32)
    assets = Path(__file__).parent / "web"

    class VoiceStudioHandler(base):
        def reply(self, code, value):
            raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
            self.send_bytes(code, raw, "application/json; charset=utf-8")

        def send_bytes(self, code, raw, content_type, filename=None):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(raw)

        def send_audio(self, path):
            size = path.stat().st_size
            start, end, code = 0, size - 1, 200
            requested = self.headers.get("Range")
            if requested:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
                if not match or not any(match.groups()):
                    return self.reply(416, {"ok": False, "error": "invalid_range"})
                left, right = match.groups()
                if left:
                    start = int(left)
                    end = min(int(right), end) if right else end
                else:
                    start = max(0, size - int(right))
                if start > end or start >= size:
                    return self.reply(416, {"ok": False, "error": "invalid_range"})
                code = 206
            self.send_response(code)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "audio/wav")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-store")
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with path.open("rb") as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

        def _serve(self, path):
            if Path(path).resolve() != (project_root / "zoeos_ui/web/index.html").resolve():
                return super()._serve(path)
            text = Path(path).read_text()
            addition = '<link rel="stylesheet" href="/web/voice-studio.css"><script src="/web/voice-studio.js"></script>'
            self.send_bytes(200, text.replace("</body>", addition + "</body>").encode(), "text/html; charset=utf-8")

        def trusted_host(self):
            values = self.headers.get_all("Host", [])
            if len(values) != 1 or any(c in values[0] for c in "/\\@#?") or any(c.isspace() for c in values[0]):
                return False
            try:
                parsed = urlparse("//" + values[0])
                host = parsed.hostname
                _ = parsed.port
            except ValueError:
                return False
            if not host:
                return False
            allowed = {"localhost", "127.0.0.1", "::1"}
            bound = str(self.server.server_address[0]).lower()
            if bound not in {"0.0.0.0", "::", ""}:
                allowed.add(bound)
            allowed.update(h.strip().lower() for h in os.getenv("ZOEVOICEGEN_STUDIO_ALLOWED_HOSTS", "").split(",") if h.strip())
            return host.lower() in allowed

        def same_origin(self):
            if not self.trusted_host():
                return False
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlparse(origin)
                if parsed.scheme not in {"http", "https"} or parsed.netloc != self.headers.get("Host"):
                    return False
            return True

        def do_GET(self):
            if not self.trusted_host():
                return self.reply(403, {"ok": False, "error": "untrusted_host"})
            parsed = urlparse(self.path)
            if parsed.path in {"/web/voice-studio.js", "/web/voice-studio.css"}:
                path = assets / parsed.path.rsplit("/", 1)[1]
                return self.send_bytes(200, path.read_bytes(), "text/javascript" if path.suffix == ".js" else "text/css")
            if parsed.path == "/api/voice/health":
                report = studio.voice_health()
                return self.reply(200 if report.get("ok") else 503, report)
            if not parsed.path.startswith(PREFIX):
                return super().do_GET()
            if not self.same_origin():
                return self.reply(403, {"ok": False, "error": "cross_origin_request_rejected"})
            query = parse_qs(parsed.query)
            def arg(key):
                return query.get(key, [""])[0]
            action = parsed.path[len(PREFIX):]
            try:
                if action == "state":
                    selection_error = None
                    try:
                        active_profile_id = studio.store.active_id()
                    except (ValueError, OSError):
                        active_profile_id = None
                        selection_error = "invalid_voice_selection"
                    profiles = studio.store.list_profiles()
                    if active_profile_id is not None and not any(p["id"] == active_profile_id for p in profiles):
                        active_profile_id = None
                        selection_error = "profile_not_found"
                    return self.reply(200, {"ok": True, "token": token, "active_profile_id": active_profile_id,
                                            "selection_error": selection_error,
                                            "profiles": profiles, "jobs": studio.jobs()[-50:],
                                            "studio_version": "0.1.0", "engine_version": "1.3"})
                if action == "health":
                    return self.reply(200, {"ok": True, **studio.doctor()})
                if action == "profiles/export":
                    return self.send_bytes(200, studio.export_profile(arg("profile_id")),
                                           "application/zip", "ZoeVoiceGen-profile.zvoice")
                if action == "sample":
                    return self.send_audio(studio.store.sample_path(arg("profile_id"), arg("sample_id")))
                if action == "preview":
                    job = studio.job(arg("job_id"))
                    path = studio.workdir(job["id"]) / "preview.wav"
                    if job["state"] != "completed" or digest(path) != job["result"]["preview_sha256"]:
                        raise ValueError("validated_preview_not_available")
                    return self.send_audio(path)
                return self.reply(404, {"ok": False, "error": "studio_route_not_found"})
            except (ValueError, OSError, KeyError, zipfile.BadZipFile, subprocess.TimeoutExpired) as exc:
                return self.reply(400, {"ok": False, "error": str(exc)[:240]})

        def read_json(self, *, require_token=True):
            if not self.same_origin() or (require_token and not hmac.compare_digest(self.headers.get("X-Zoe-Studio-Token", ""), token)):
                raise PermissionError("studio_request_not_authorised")
            if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding"):
                raise ValueError("json_body_required")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 800000:
                raise ValueError("request_size_limit")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("json_object_required")
            return body

        def staged_source(self, value):
            # Compatibility with the existing ChatBox, without accepting arbitrary server paths.
            root = runtime.attachment_stager.root.resolve()
            path = Path(str(value)).resolve()
            if path.parent != root or not path.is_file():
                raise ValueError("source_must_be_a_staged_chat_attachment")
            meta = root / (path.stem + ".json")
            data = json.loads(meta.read_text())
            if data.get("state") != "ready" or data.get("sha256") != digest(path):
                raise ValueError("staged_attachment_integrity_failed")
            return path

        def do_POST(self):
            if not self.trusted_host():
                return self.reply(403, {"ok": False, "error": "untrusted_host"})
            parsed = urlparse(self.path)
            selected_profile = None
            voice_route = parsed.path in {"/api/voice/convert", "/api/voice/tts"}
            if voice_route:
                try:
                    selected_profile = studio.store.active_id()
                except (ValueError, OSError):
                    return self.reply(409, {"ok": False, "error": "invalid_voice_selection", "fallback": False})
            using_profile = selected_profile is not None
            if not parsed.path.startswith(PREFIX) and not using_profile:
                return super().do_POST()
            try:
                body = self.read_json(require_token=not using_profile)
                if using_profile and parsed.path == "/api/voice/tts":
                    if set(body) - {"text", "mode", "mark_synthetic"} or body.get("mode", "native_tts") != "native_tts":
                        raise ValueError("selected_voice_speech_uses_native_source_only")
                    return self.reply(200, studio.synthesize_selected(selected_profile, body.get("text"),
                                                                      mark_synthetic=body.get("mark_synthetic")))
                if using_profile:
                    allowed = {"source_audio", "target_reference", "pitch_shift", "formant_shift", "retrieval_strength"}
                    if set(body) - allowed or body.get("target_reference") or any(body.get(k, 0) not in (None, 0, 0.0) for k in ("pitch_shift", "formant_shift", "retrieval_strength")):
                        raise ValueError("studio_engineering_conversion_uses_selected_profile_with_default_settings_only")
                    return self.reply(200, studio.convert(selected_profile, self.staged_source(body.get("source_audio"))))
                action = parsed.path[len(PREFIX):]
                store = studio.store
                if action == "profiles/create":
                    result = {"profile": store.create(body.get("name", ""), body.get("authorised"))}
                elif action == "profiles/select":
                    result = {"profile": store.select(body.get("profile_id"))}
                elif action == "profiles/clear":
                    with store.lock:
                        atomic_json(store.root / "selection.json", {"profile_id": None})
                    result = {"active_profile_id": None}
                elif action == "checkpoints/select":
                    result = {"profile": studio.select_checkpoint(body.get("profile_id"), body.get("checkpoint_id"))}
                elif action == "uploads/begin":
                    package = body.get("package") is True
                    if package and body.get("authorised") is not True:
                        raise ValueError("voice_authorisation_required")
                    result = store.begin(body.get("profile_id"), body.get("filename", ""), body.get("size"), package=package)
                elif action == "uploads/chunk":
                    result = store.chunk(body.get("upload_id"), body.get("index"), body.get("data"))
                elif action == "uploads/commit":
                    result = store.commit(body.get("upload_id"), body.get("sha256"))
                elif action == "uploads/cancel":
                    store.cancel_upload(body.get("upload_id")); result = {}
                elif action == "samples/remove":
                    with store.lock:
                        if studio.busy(body.get("profile_id")):
                            raise ValueError("cannot_remove_recordings_during_training")
                        store.remove_sample(body.get("profile_id"), body.get("sample_id"))
                    result = {}
                elif action == "training/preflight":
                    result = studio.preflight(body.get("profile_id"), body.get("epochs", 20), body.get("batch_size", 2))
                elif action == "training/start":
                    result = {"job": studio.start(body.get("profile_id"), body.get("epochs", 20), body.get("batch_size", 2),
                                                   confirmed=body.get("confirmed"), clean_voice_confirmed=body.get("clean_voice_confirmed"),
                                                   resume_job_id=body.get("resume_job_id"))}
                elif action == "training/cancel":
                    result = {"job": studio.cancel(body.get("job_id"))}
                else:
                    return self.reply(404, {"ok": False, "error": "studio_route_not_found"})
                return self.reply(200, {"ok": True, **result})
            except PermissionError as exc:
                return self.reply(403, {"ok": False, "error": str(exc)})
            except RuntimeError as exc:
                return self.reply(503, {"ok": False, "error": str(exc)[:240], "fallback": False})
            except (ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile, subprocess.TimeoutExpired) as exc:
                return self.reply(400, {"ok": False, "error": str(exc)[:240], **({"fallback": False} if using_profile else {})})
    return VoiceStudioHandler
