from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import argparse
import base64
import binascii
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import uuid
from urllib import request

from .package_repair import extract_verified_package
from .runner import ZoeVoiceGenRunner as LegacyZoeVoiceGenRunner, _sha256_file

SUPPORTED_OPERATIONS = {"native_tts", "quick_clone_tts", "voice_isolation", "voice_conversion"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode_base64_parts(parts: list[Path]) -> bytes:
    """Decode concatenated base64 release parts, accepting omitted final padding only."""
    encoded = "".join(part.read_text(encoding="ascii").strip() for part in parts)
    remainder = len(encoded) % 4
    if remainder == 1:
        raise RuntimeError("voicegen_module_base64_length_invalid")
    if remainder:
        encoded += "=" * (4 - remainder)
    try:
        return base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RuntimeError("voicegen_module_base64_invalid") from exc


class ZoeVoiceGenRunner(LegacyZoeVoiceGenRunner):
    """Versioned ZoeVoiceGen module bridge for ZoeOS.

    External HTTP/CLI backends still take precedence. If neither is configured,
    the bridge reconstructs the release selected by modules/ZoeVoiceGen/CURRENT.json,
    verifies its SHA-256, safely extracts either a normal ZIP or an explicitly
    recoverable CRC-verified local-header stream, and executes that release's backend.py.
    """

    def __init__(self, runtime_root: str | os.PathLike | None = None):
        super().__init__(runtime_root)
        self.bundled_backend: str | None = None
        self.bundled_module_version: str | None = None
        self.bundled_module_error: str | None = None
        self.bundled_module_archive_mode: str | None = None
        self.bundled_module_member_count: int | None = None
        if not self.url and not self.command:
            project_root = Path(__file__).resolve().parents[2]
            backend = self._resolve_bundled_module(project_root)
            if backend is not None:
                self.command = f"{shlex.quote(sys.executable)} {shlex.quote(str(backend))}"
                self.bundled_backend = str(backend)

    def _resolve_bundled_module(self, project_root: Path) -> Path | None:
        module_root = project_root / "modules" / "ZoeVoiceGen"
        current_path = module_root / "CURRENT.json"
        if not current_path.exists():
            self.bundled_module_error = "voicegen_module_pointer_missing"
            return None
        try:
            current = json.loads(current_path.read_text(encoding="utf-8"))
            version = str(current["version"])
            release_dir = (module_root / str(current["release_path"])).resolve()
            module_resolved = module_root.resolve()
            if release_dir != module_resolved and module_resolved not in release_dir.parents:
                raise RuntimeError("voicegen_module_release_outside_root")
            parts = sorted(release_dir.glob(str(current.get("archive_parts_glob") or "package.part*")))
            if not parts:
                raise RuntimeError("voicegen_module_parts_missing")
            archive = _decode_base64_parts(parts)
            expected = str(current["archive_sha256"]).lower()
            if hashlib.sha256(archive).hexdigest() != expected:
                raise RuntimeError("voicegen_module_checksum_mismatch")

            cache_root = self.runtime_root / "modules" / version
            backend = cache_root / str(current["entrypoint"])
            if not backend.exists():
                stage = self.runtime_root / "modules" / f".{version}.extracting"
                shutil.rmtree(stage, ignore_errors=True)
                extract_root = stage / "content"
                report = extract_verified_package(archive, extract_root)
                expected_format = str(current.get("archive_format") or "zip")
                if report["mode"] != expected_format:
                    raise RuntimeError(
                        f"voicegen_module_archive_format_mismatch:{report['mode']}:{expected_format}"
                    )
                shutil.rmtree(cache_root, ignore_errors=True)
                extract_root.replace(cache_root)
                shutil.rmtree(stage, ignore_errors=True)
                self.bundled_module_archive_mode = report["mode"]
                self.bundled_module_member_count = int(report["member_count"])
            else:
                self.bundled_module_archive_mode = str(current.get("archive_format") or "zip")
            if not backend.exists():
                raise RuntimeError("voicegen_module_entrypoint_missing")
            self.bundled_module_version = version
            self.bundled_module_error = None
            return backend
        except Exception as exc:
            self.bundled_module_error = str(exc) or exc.__class__.__name__
            return None

    def _command_health(self) -> dict | None:
        if not self._command_ready():
            return None
        try:
            completed = subprocess.run(
                self._command_parts() + ["--health"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=20.0,
                check=False,
            )
            if completed.returncode != 0:
                return None
            body = json.loads((completed.stdout or "{}").strip())
            return body if isinstance(body, dict) else None
        except Exception:
            return None

    def _http_health_v13(self) -> dict:
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = request.Request(self.url + "/health", headers=headers, method="GET")
        try:
            with request.urlopen(req, timeout=5.0) as response:
                body = json.loads(response.read().decode("utf-8") or "{}")
            return {
                "ok": bool(body.get("ok", True)),
                "backend": "http",
                "engine": str(body.get("engine") or "ZoeVoiceGen"),
                "version": body.get("version"),
                "modes": body.get("modes") or ["native_tts", "quick_clone_tts"],
                "operations": body.get("operations") or {},
            }
        except Exception as exc:
            return {"ok": False, "backend": "http", "error": f"{exc.__class__.__name__}: {exc}"}

    def health(self) -> dict:
        backend = self._backend_kind()
        if backend == "http":
            result = self._http_health_v13()
        elif backend == "command":
            ready = self._command_ready()
            detailed = self._command_health() if ready else None
            result = {
                "ok": bool(ready and (detailed is None or detailed.get("ok", True))),
                "backend": "command",
                "engine": (detailed or {}).get("engine") or "ZoeVoiceGen CLI",
                "version": (detailed or {}).get("version"),
                "modes": ["native_tts", "quick_clone_tts"],
                "operations": (detailed or {}).get("operations") or {},
                "bundled_backend": self.bundled_backend,
                "bundled_module_version": self.bundled_module_version,
                "bundled_module_error": self.bundled_module_error,
                "bundled_module_archive_mode": self.bundled_module_archive_mode,
                "bundled_module_member_count": self.bundled_module_member_count,
            }
            if not ready:
                result["error"] = "voicegen_command_not_executable"
        else:
            result = {
                "ok": False,
                "backend": "none",
                "engine": "ZoeVoiceGen",
                "error": "voicegen_backend_not_configured",
                "modes": ["native_tts", "quick_clone_tts"],
                "operations": {},
                "bundled_backend": self.bundled_backend,
                "bundled_module_version": self.bundled_module_version,
                "bundled_module_error": self.bundled_module_error,
                "bundled_module_archive_mode": self.bundled_module_archive_mode,
                "bundled_module_member_count": self.bundled_module_member_count,
            }
        result.update({
            "voice_id": self.voice_id,
            "default_mode": self.default_mode,
            "synthetic_marking_requested_by_default": self.synthetic_marking,
            "browser_tts_fallback_is_external": True,
        })
        return result

    def operation_ready(self, operation: str) -> bool:
        if operation not in SUPPORTED_OPERATIONS:
            return False
        report = self.health()
        if not report.get("ok"):
            return False
        operations = report.get("operations") or {}
        if operation in operations:
            return bool((operations.get(operation) or {}).get("ready"))
        return operation in {"native_tts", "quick_clone_tts"}

    def synthesize(self, text: str, *, mode: str | None = None, reference_audio=None,
                   mark_synthetic: bool | None = None) -> dict:
        selected = mode or self.default_mode
        if not self.operation_ready(selected):
            raise RuntimeError(f"voicegen_operation_not_ready:{selected}")
        return super().synthesize(
            text,
            mode=selected,
            reference_audio=reference_audio,
            mark_synthetic=mark_synthetic,
        )

    def process_audio(self, operation: str, source_audio, *, target_reference=None, **settings) -> dict:
        if operation not in {"voice_isolation", "voice_conversion"}:
            raise ValueError(f"unsupported_audio_operation:{operation}")
        source = Path(source_audio).expanduser().resolve() if source_audio else None
        if source is None or not source.exists() or not source.is_file():
            raise ValueError("source_audio_required")
        reference = Path(target_reference).expanduser().resolve() if target_reference else None
        if reference is not None and (not reference.exists() or not reference.is_file()):
            raise ValueError("target_reference_missing")
        if not self.operation_ready(operation):
            raise RuntimeError(f"voicegen_operation_not_ready:{operation}")

        artifact_id = "voice_" + uuid.uuid4().hex
        self.audio_root.mkdir(parents=True, exist_ok=True)
        self.request_root.mkdir(parents=True, exist_ok=True)
        self.provenance_root.mkdir(parents=True, exist_ok=True)
        output_path = self.audio_root / f"{artifact_id}.wav"
        request_path = self.request_root / f"{artifact_id}.json"
        payload = {
            "schema_version": 1,
            "operation": operation,
            "source_audio": str(source),
            "target_reference": str(reference) if reference else None,
            **{k: v for k, v in settings.items() if v is not None},
        }
        request_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        health = self.health()
        try:
            if health["backend"] == "command":
                meta = self._run_command(request_path, output_path)
            elif health["backend"] == "http":
                wire = dict(payload)
                wire["source_audio_base64"] = base64.b64encode(source.read_bytes()).decode("ascii")
                wire.pop("source_audio", None)
                if reference:
                    wire["target_reference_audio_base64"] = base64.b64encode(reference.read_bytes()).decode("ascii")
                    wire.pop("target_reference", None)
                endpoint = "/isolate" if operation == "voice_isolation" else "/convert"
                headers = {"Accept": "audio/wav, application/json", "Content-Type": "application/json"}
                if self.token:
                    headers["Authorization"] = f"Bearer {self.token}"
                req = request.Request(
                    self.url + endpoint,
                    data=json.dumps(wire).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with request.urlopen(req, timeout=300.0) as response:
                    content_type = str(response.headers.get("Content-Type") or "").lower()
                    raw = response.read()
                if "application/json" in content_type:
                    body = json.loads(raw.decode("utf-8"))
                    encoded = body.get("audio_base64")
                    if not encoded:
                        raise RuntimeError("voicegen_http_response_missing_audio")
                    output_path.write_bytes(base64.b64decode(encoded))
                    meta = {"engine": body.get("engine") or "ZoeVoiceGen", "model": body.get("model")}
                elif content_type.startswith("audio/"):
                    output_path.write_bytes(raw)
                    meta = {"engine": "ZoeVoiceGen", "model": None}
                else:
                    raise RuntimeError(f"voicegen_http_unexpected_content_type:{content_type or 'missing'}")
            else:
                raise RuntimeError("voicegen_backend_not_ready")

            audio = self._validate_output(output_path)
            provenance = {
                "schema_version": 1,
                "artifact_id": artifact_id,
                "created_at": _now(),
                "project": "ZoeVoiceGen",
                "project_version": self.bundled_module_version or health.get("version") or "1.3",
                "operation": operation,
                "backend": health["backend"],
                "engine": meta.get("engine"),
                "model": meta.get("model"),
                "source_sha256": _sha256_file(source),
                "target_reference_sha256": _sha256_file(reference) if reference else None,
                "settings": {k: v for k, v in settings.items() if v is not None},
                "audio": audio,
            }
            (self.provenance_root / f"{artifact_id}.provenance.json").write_text(
                json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            return {
                "ok": True,
                "artifact_id": artifact_id,
                "operation": operation,
                "backend": health["backend"],
                "engine": meta.get("engine"),
                "model": meta.get("model"),
                "audio_format": "wav",
                "duration_seconds": audio["duration_seconds"],
                "sample_rate": audio["sample_rate"],
                "channels": audio["channels"],
                "provenance_id": artifact_id + ".provenance",
            }
        except Exception:
            try:
                output_path.unlink()
            except OSError:
                pass
            raise
        finally:
            try:
                request_path.unlink()
            except OSError:
                pass

    def isolate(self, source_audio, *, target_reference=None, **settings) -> dict:
        return self.process_audio("voice_isolation", source_audio, target_reference=target_reference, **settings)

    def convert(self, source_audio, *, target_reference=None, **settings) -> dict:
        return self.process_audio("voice_conversion", source_audio, target_reference=target_reference, **settings)


def main(argv=None):
    parser = argparse.ArgumentParser(description="ZoeVoiceGen versioned module bridge")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("health")
    tts = sub.add_parser("tts")
    tts.add_argument("text")
    tts.add_argument("--mode", choices=["native_tts", "quick_clone_tts"], default=None)
    tts.add_argument("--reference")
    args = parser.parse_args(argv)
    runner = ZoeVoiceGenRunner()
    try:
        if args.command == "health":
            result = runner.health()
        else:
            result = runner.synthesize(args.text, mode=args.mode, reference_audio=args.reference)
    except Exception as exc:
        result = {"ok": False, "error": f"{exc.__class__.__name__}: {exc}"}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
