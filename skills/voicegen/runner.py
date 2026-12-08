from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import base64
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import uuid
import wave
from contextlib import nullcontext
from urllib import error, request


SUPPORTED_MODES = {"native_tts", "quick_clone_tts"}
DEFAULT_MAX_TEXT = 5000
DEFAULT_MAX_REFERENCE_BYTES = 30 * 1024 * 1024


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _env_true(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ReferenceReport:
    ok: bool
    path: str | None = None
    format: str | None = None
    duration_seconds: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    sample_width_bytes: int | None = None
    size_bytes: int | None = None
    sha256: str | None = None
    blockers: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)


class ReferenceValidator:
    """Validate authorised short reference clips before Quick Clone TTS.

    v0.13 intentionally validates WAV directly with the Python standard
    library. Other formats can first be passed through ZoeVoiceGen's voice
    isolation/preprocessing engine when that backend is configured.
    """

    def __init__(self, *, max_bytes: int = DEFAULT_MAX_REFERENCE_BYTES,
                 min_seconds: float = 1.0, max_seconds: float = 30.0,
                 min_sample_rate: int = 16000):
        self.max_bytes = int(max_bytes)
        self.min_seconds = float(min_seconds)
        self.max_seconds = float(max_seconds)
        self.min_sample_rate = int(min_sample_rate)

    def validate(self, value: str | os.PathLike) -> ReferenceReport:
        path = Path(value).expanduser()
        blockers: list[str] = []
        warnings: list[str] = []
        if not path.exists() or not path.is_file():
            return ReferenceReport(False, blockers=("reference_missing",))
        size = path.stat().st_size
        if size <= 44:
            blockers.append("reference_empty_or_invalid")
        if size > self.max_bytes:
            blockers.append("reference_too_large")
        suffix = path.suffix.lower()
        if suffix != ".wav":
            blockers.append("reference_requires_preprocessed_wav")
            return ReferenceReport(
                False,
                path=str(path),
                format=suffix.lstrip(".") or "unknown",
                size_bytes=size,
                sha256=_sha256_file(path),
                blockers=tuple(blockers),
            )
        try:
            with wave.open(str(path), "rb") as audio:
                frames = audio.getnframes()
                sample_rate = audio.getframerate()
                channels = audio.getnchannels()
                sample_width = audio.getsampwidth()
                duration = frames / sample_rate if sample_rate else 0.0
        except (wave.Error, EOFError):
            blockers.append("reference_invalid_wav")
            return ReferenceReport(
                False,
                path=str(path),
                format="wav",
                size_bytes=size,
                sha256=_sha256_file(path),
                blockers=tuple(blockers),
            )
        if duration < self.min_seconds:
            blockers.append("reference_too_short")
        if duration > self.max_seconds:
            blockers.append("reference_too_long")
        if sample_rate < self.min_sample_rate:
            blockers.append("reference_sample_rate_too_low")
        if channels not in (1, 2):
            blockers.append("reference_channel_count_unsupported")
        if sample_width < 2:
            warnings.append("reference_low_bit_depth")
        return ReferenceReport(
            not blockers,
            path=str(path),
            format="wav",
            duration_seconds=round(duration, 4),
            sample_rate=sample_rate,
            channels=channels,
            sample_width_bytes=sample_width,
            size_bytes=size,
            sha256=_sha256_file(path),
            blockers=tuple(blockers),
            warnings=tuple(warnings),
        )


class ZoeVoiceGenRunner:
    """ZoeOS runtime bridge for the canonical ZoeVoiceGen v1.2 workflow.

    The bridge supports two real backend contracts:
      1. a local/private HTTP ZoeVoiceGen service (`ZOEVOICEGEN_URL`), or
      2. a local CLI (`ZOEVOICEGEN_COMMAND`) accepting `--request` and
         `--output` arguments.

    It never fabricates audio when neither backend is ready. Browser TTS stays
    a clearly identified UI fallback outside this runner.
    """

    def __init__(self, runtime_root: str | os.PathLike | None = None, *, activity_bus=None):
        self.activity_bus = activity_bus
        root = runtime_root or os.getenv("ZOEVOICEGEN_RUNTIME_ROOT") or ".zoeos_runtime/voicegen"
        self.runtime_root = Path(root)
        self.audio_root = self.runtime_root / "audio"
        self.request_root = self.runtime_root / "requests"
        self.provenance_root = self.runtime_root / "provenance"
        self.url = os.getenv("ZOEVOICEGEN_URL", "").strip().rstrip("/")
        self.token = os.getenv("ZOEVOICEGEN_TOKEN", "").strip()
        self.command = os.getenv("ZOEVOICEGEN_COMMAND", "").strip()
        self.default_mode = os.getenv("ZOEVOICEGEN_TTS_MODE", "native_tts").strip() or "native_tts"
        self.voice_id = os.getenv("ZOEVOICEGEN_VOICE_ID", "zoe").strip() or "zoe"
        self.synthetic_marking = _env_true("ZOEVOICEGEN_SYNTHETIC_MARKING", False)
        self.validator = ReferenceValidator()

    def _backend_kind(self) -> str:
        if self.url:
            return "http"
        if self.command:
            return "command"
        return "none"

    def _command_parts(self) -> list[str]:
        return shlex.split(self.command) if self.command else []

    def _command_ready(self) -> bool:
        parts = self._command_parts()
        if not parts:
            return False
        executable = parts[0]
        if os.path.sep in executable:
            path = Path(executable).expanduser()
            return path.exists() and os.access(path, os.X_OK)
        return shutil.which(executable) is not None

    def _http_health(self) -> dict:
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
                "modes": body.get("modes") or sorted(SUPPORTED_MODES),
            }
        except Exception as exc:
            return {
                "ok": False,
                "backend": "http",
                "error": f"{exc.__class__.__name__}: {exc}",
            }

    def health(self) -> dict:
        backend = self._backend_kind()
        if backend == "http":
            result = self._http_health()
        elif backend == "command":
            ready = self._command_ready()
            result = {
                "ok": ready,
                "backend": "command",
                "engine": "ZoeVoiceGen CLI",
                "modes": sorted(SUPPORTED_MODES),
            }
            if not ready:
                result["error"] = "voicegen_command_not_executable"
        else:
            result = {
                "ok": False,
                "backend": "none",
                "engine": "ZoeVoiceGen",
                "error": "voicegen_backend_not_configured",
                "modes": sorted(SUPPORTED_MODES),
            }
        result.update({
            "voice_id": self.voice_id,
            "default_mode": self.default_mode,
            "synthetic_marking_requested_by_default": self.synthetic_marking,
            "browser_tts_fallback_is_external": True,
        })
        return result

    def _validate_request(self, text: str, mode: str, reference_audio=None) -> tuple[str, ReferenceReport | None]:
        clean = " ".join(str(text or "").strip().split())
        if not clean:
            raise ValueError("tts_text_required")
        if len(clean) > DEFAULT_MAX_TEXT:
            raise ValueError("tts_text_too_long")
        if mode not in SUPPORTED_MODES:
            raise ValueError(f"unsupported_tts_mode:{mode}")
        reference = None
        if mode == "quick_clone_tts":
            if not reference_audio:
                raise ValueError("quick_clone_reference_required")
            reference = self.validator.validate(reference_audio)
            if not reference.ok:
                raise ValueError("quick_clone_reference_invalid:" + ",".join(reference.blockers))
        return clean, reference

    def _prepare(self, text: str, mode: str, reference: ReferenceReport | None, mark_synthetic: bool):
        artifact_id = "voice_" + uuid.uuid4().hex
        self.audio_root.mkdir(parents=True, exist_ok=True)
        self.request_root.mkdir(parents=True, exist_ok=True)
        self.provenance_root.mkdir(parents=True, exist_ok=True)
        output_path = self.audio_root / f"{artifact_id}.wav"
        request_path = self.request_root / f"{artifact_id}.json"
        payload = {
            "schema_version": 1,
            "operation": "tts",
            "mode": mode,
            "voice_id": self.voice_id,
            "text": text,
            "output_format": "wav",
            "mark_synthetic": bool(mark_synthetic),
            "reference": reference.to_dict() if reference else None,
        }
        request_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return artifact_id, output_path, request_path, payload

    def _run_http(self, payload: dict, output_path: Path) -> dict:
        wire = dict(payload)
        reference = wire.get("reference")
        if reference and reference.get("path"):
            reference_path = Path(reference["path"])
            raw_reference = reference_path.read_bytes()
            wire["reference_audio_base64"] = base64.b64encode(raw_reference).decode("ascii")
            wire["reference"] = {key: value for key, value in reference.items() if key != "path"}
        headers = {
            "Accept": "audio/wav, application/json",
            "Content-Type": "application/json",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = request.Request(
            self.url + "/tts",
            data=json.dumps(wire).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=120.0) as response:
                content_type = str(response.headers.get("Content-Type") or "").lower()
                raw = response.read()
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            raise RuntimeError(f"voicegen_http_error:{exc.code}:{detail}") from exc
        if "application/json" in content_type:
            body = json.loads(raw.decode("utf-8"))
            encoded = body.get("audio_base64")
            if not encoded:
                raise RuntimeError("voicegen_http_response_missing_audio")
            output_path.write_bytes(base64.b64decode(encoded))
            return {
                "engine": body.get("engine") or "ZoeVoiceGen",
                "model": body.get("model"),
                "synthetic_marking_applied": bool(body.get("synthetic_marking_applied", False)),
            }
        if not content_type.startswith("audio/"):
            raise RuntimeError(f"voicegen_http_unexpected_content_type:{content_type or 'missing'}")
        output_path.write_bytes(raw)
        return {"engine": "ZoeVoiceGen", "synthetic_marking_applied": False}

    def _run_command(self, request_path: Path, output_path: Path) -> dict:
        command = self._command_parts() + ["--request", str(request_path), "--output", str(output_path)]
        completed = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=180.0,
            check=False,
        )
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "voicegen_command_failed").strip()[:1000]
            raise RuntimeError(f"voicegen_command_failed:{completed.returncode}:{detail}")
        metadata = {}
        stdout = (completed.stdout or "").strip()
        if stdout.startswith("{"):
            try:
                metadata = json.loads(stdout)
            except json.JSONDecodeError:
                metadata = {}
        return {
            "engine": metadata.get("engine") or "ZoeVoiceGen CLI",
            "model": metadata.get("model"),
            "synthetic_marking_applied": bool(metadata.get("synthetic_marking_applied", False)),
        }

    @staticmethod
    def _validate_output(path: Path) -> dict:
        if not path.exists() or path.stat().st_size <= 44:
            raise RuntimeError("voicegen_output_missing_or_empty")
        try:
            with wave.open(str(path), "rb") as audio:
                frames = audio.getnframes()
                rate = audio.getframerate()
                channels = audio.getnchannels()
                duration = frames / rate if rate else 0.0
        except (wave.Error, EOFError) as exc:
            raise RuntimeError("voicegen_output_invalid_wav") from exc
        if duration <= 0:
            raise RuntimeError("voicegen_output_has_no_audio")
        return {
            "duration_seconds": round(duration, 4),
            "sample_rate": rate,
            "channels": channels,
            "size_bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
        }

    def synthesize(self, text: str, *, mode: str | None = None, reference_audio=None,
                   mark_synthetic: bool | None = None) -> dict:
        scope = (self.activity_bus.activity_scope("speech_output", owner_authorized=True)
                 if self.activity_bus is not None else nullcontext())
        with scope:
            return self._synthesize(text, mode=mode, reference_audio=reference_audio,
                                    mark_synthetic=mark_synthetic)

    def _synthesize(self, text: str, *, mode: str | None = None, reference_audio=None,
                    mark_synthetic: bool | None = None) -> dict:
        selected_mode = mode or self.default_mode
        mark = self.synthetic_marking if mark_synthetic is None else bool(mark_synthetic)
        clean, reference = self._validate_request(text, selected_mode, reference_audio)
        health = self.health()
        if not health.get("ok"):
            raise RuntimeError(health.get("error") or "voicegen_backend_not_ready")
        artifact_id, output_path, request_path, payload = self._prepare(clean, selected_mode, reference, mark)
        backend = health["backend"]
        try:
            if backend == "http":
                backend_metadata = self._run_http(payload, output_path)
            elif backend == "command":
                backend_metadata = self._run_command(request_path, output_path)
            else:
                raise RuntimeError("voicegen_backend_not_ready")

            audio = self._validate_output(output_path)
            provenance = {
                "schema_version": 1,
                "artifact_id": artifact_id,
                "created_at": _now(),
                "project": "ZoeVoiceGen",
                "project_version": "1.2",
                "operation": "tts",
                "mode": selected_mode,
                "voice_id": self.voice_id,
                "backend": backend,
                "engine": backend_metadata.get("engine"),
                "model": backend_metadata.get("model"),
                "text_sha256": _sha256_bytes(clean.encode("utf-8")),
                "text_character_count": len(clean),
                "reference_sha256": reference.sha256 if reference else None,
                "reference_duration_seconds": reference.duration_seconds if reference else None,
                "synthetic_marking_requested": mark,
                "synthetic_marking_applied": bool(backend_metadata.get("synthetic_marking_applied", False)),
                "audio": audio,
            }
            provenance_path = self.provenance_root / f"{artifact_id}.provenance.json"
            provenance_path.write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
            return {
                "ok": True,
                "artifact_id": artifact_id,
                "mode": selected_mode,
                "voice_id": self.voice_id,
                "backend": backend,
                "engine": backend_metadata.get("engine"),
                "model": backend_metadata.get("model"),
                "audio_format": "wav",
                "duration_seconds": audio["duration_seconds"],
                "sample_rate": audio["sample_rate"],
                "channels": audio["channels"],
                "synthetic_marking_requested": mark,
                "synthetic_marking_applied": bool(backend_metadata.get("synthetic_marking_applied", False)),
                "provenance_id": artifact_id + ".provenance",
            }
        except Exception:
            try:
                output_path.unlink()
            except OSError:
                pass
            raise
        finally:
            # Request JSON contains raw TTS text and must be ephemeral on both
            # successful and failed executions. Provenance stores only hashes.
            try:
                request_path.unlink()
            except OSError:
                pass

    def artifact_path(self, artifact_id: str) -> Path | None:
        if not artifact_id.startswith("voice_") or not artifact_id[6:].isalnum():
            return None
        candidate = (self.audio_root / f"{artifact_id}.wav").resolve()
        root = self.audio_root.resolve()
        if root not in candidate.parents:
            return None
        return candidate if candidate.exists() and candidate.is_file() else None

    def provenance_path(self, artifact_id: str) -> Path | None:
        if not artifact_id.startswith("voice_") or not artifact_id[6:].isalnum():
            return None
        candidate = (self.provenance_root / f"{artifact_id}.provenance.json").resolve()
        root = self.provenance_root.resolve()
        if root not in candidate.parents:
            return None
        return candidate if candidate.exists() and candidate.is_file() else None


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="ZoeVoiceGen runtime bridge")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("health")
    tts = sub.add_parser("tts")
    tts.add_argument("text")
    tts.add_argument("--mode", choices=sorted(SUPPORTED_MODES), default=None)
    tts.add_argument("--reference")
    args = parser.parse_args(argv)
    runner = ZoeVoiceGenRunner()
    if args.command == "health":
        result = runner.health()
    else:
        try:
            result = runner.synthesize(args.text, mode=args.mode, reference_audio=args.reference)
        except Exception as exc:
            result = {"ok": False, "error": f"{exc.__class__.__name__}: {exc}"}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
