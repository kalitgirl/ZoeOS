"""Configurable ComfyUI executor for ZoeOS's animation sub-skill.

No model is downloaded or executed inside ZoeOS. ComfyUI supplies its available
node/model inventory, accepts an uploaded chat image, and queues the native Wan
graph. Only downloaded MP4s with validated video streams enter the artifact
registry; an inventory check is never described as a completed GPU render.
"""
from __future__ import annotations
from contextlib import nullcontext

import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import struct
import subprocess
import time
from typing import Any, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

from .workflow import (
    LORA_FILENAMES, PROFILE_ID, REQUIRED_NODES, SOURCE_BUCKET,
    build_workflow, choices, input_spec,
)

MODEL_INPUTS = {
    "high_model": ("UNETLoader", "unet_name"),
    "low_model": ("UNETLoader", "unet_name"),
    "high_lora": ("LoraLoaderModelOnly", "lora_name"),
    "low_lora": ("LoraLoaderModelOnly", "lora_name"),
    "text_encoder": ("CLIPLoader", "clip_name"),
    "vae": ("VAELoader", "vae_name"),
}
MAX_IMAGE_BYTES = 50 * 1024 * 1024
MAX_JSON_BYTES = 32 * 1024 * 1024
MAX_VIDEO_BYTES = 512 * 1024 * 1024
ID_PATTERN = re.compile(r"[a-f0-9]{32}\Z")


class AnimationError(RuntimeError):
    def __init__(self, code: str, message: str, **details: Any):
        super().__init__(message)
        self.code = code
        self.details = details


def _model_matches(role: str, name: str) -> bool:
    basename = name.replace("\\", "/").rsplit("/", 1)[-1]
    stem = re.sub(r"[^a-z0-9]", "", basename.lower())
    if role in LORA_FILENAMES:
        return name.replace("\\", "/").rsplit("/", 1)[-1] == LORA_FILENAMES[role]
    if role in ("high_model", "low_model"):
        return all(part in stem for part in ("wan22", "i2v", "14b", role.split("_")[0]))
    if role == "text_encoder":
        return "umt5" in stem and "xxl" in stem
    return "wan21" in stem and "vae" in stem


def _safe_backend_file(filename: Any, subfolder: Any) -> tuple[str, str]:
    if not isinstance(filename, str) or filename in ("", ".", "..") or "/" in filename or "\\" in filename or "\x00" in filename:
        raise AnimationError("invalid_artifact", "ComfyUI returned an unsafe output filename.")
    if not isinstance(subfolder, str) or "\\" in subfolder or "\x00" in subfolder:
        raise AnimationError("invalid_artifact", "ComfyUI returned an unsafe output folder.")
    if PurePosixPath(subfolder).is_absolute() or any(part in ("..", ".") for part in subfolder.split("/") if part):
        raise AnimationError("invalid_artifact", "ComfyUI returned an unsafe output folder.")
    return filename, subfolder


class AnimationRunner:
    """Synchronous execution bridge with truthful readiness and durable artifacts.

    ``source_image.path`` must be resolved by the host's trusted chat upload store
    and confined to ``uploads_root``. Browser payloads must never be passed here
    directly. ``env={}`` explicitly represents an unconfigured backend.
    """

    def __init__(self, runtime_root: str | Path, env: Mapping[str, str] | None = None,
                 uploads_root: str | Path | None = None, activity_bus=None):
        self.activity_bus = activity_bus
        self.runtime_root = Path(runtime_root).resolve()
        self.uploads_root = Path(uploads_root).resolve() if uploads_root is not None else self.runtime_root / "uploads"
        self.artifacts_root = self.runtime_root / "animation" / "artifacts"
        self.env = dict(os.environ if env is None else env)
        self.backend_url = self.env.get("ZOEANIMATION_COMFYUI_URL", "").strip().rstrip("/")

    def _setting(self, name: str, default: float, minimum: float, maximum: float) -> float:
        try:
            value = float(self.env.get(name, default))
        except (ValueError, TypeError):
            raise AnimationError("configuration_error", f"{name} must be a number.") from None
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise AnimationError("configuration_error", f"{name} must be between {minimum:g} and {maximum:g}.")
        return value

    def _check_url(self) -> None:
        try:
            parsed = urlsplit(self.backend_url)
        except ValueError:
            raise AnimationError("configuration_error", "ZOEANIMATION_COMFYUI_URL is not a valid HTTP(S) service URL.") from None
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise AnimationError("configuration_error", "ZOEANIMATION_COMFYUI_URL must be an HTTP(S) service URL without credentials, query, or fragment.")
        try:
            parsed.port
        except ValueError:
            raise AnimationError("configuration_error", "ComfyUI URL has an invalid port.") from None

    def _request(self, endpoint: str, *, data: bytes | None = None,
                 content_type: str | None = None, limit: int = MAX_JSON_BYTES,
                 timeout: float | None = None) -> bytes:
        self._check_url()
        headers = {"Accept": "application/json"}
        if content_type:
            headers["Content-Type"] = content_type
        request = Request(self.backend_url + endpoint, data=data, headers=headers)
        deadline = timeout if timeout is not None else self._setting("ZOEANIMATION_HTTP_TIMEOUT", 15, 0.1, 120)
        try:
            with urlopen(request, timeout=deadline) as response:
                result = response.read(limit + 1)
        except HTTPError as exc:
            # Do not echo request bodies, prompts, backend tracebacks or credentials.
            raise AnimationError("backend_http_error", f"ComfyUI rejected {endpoint.split('?')[0]} (HTTP {exc.code}).") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise AnimationError("backend_unavailable", "ComfyUI could not be reached. Check its URL and running service.") from exc
        if len(result) > limit:
            raise AnimationError("backend_response_too_large", "ComfyUI returned a response larger than the configured limit.")
        return result

    def _json(self, endpoint: str, payload: dict[str, Any] | None = None,
              timeout: float | None = None) -> dict[str, Any]:
        data = json.dumps(payload).encode() if payload is not None else None
        response = self._request(endpoint, data=data, content_type="application/json" if data is not None else None, timeout=timeout)
        try:
            value = json.loads(response)
        except (ValueError, UnicodeDecodeError):
            raise AnimationError("invalid_backend_response", "ComfyUI returned invalid JSON.") from None
        if not isinstance(value, dict):
            raise AnimationError("invalid_backend_response", "ComfyUI returned an invalid response object.")
        return value

    def _inventory(self) -> tuple[dict[str, Any], dict[str, Any]]:
        return self._json("/object_info"), self._json("/system_stats")

    def _readiness(self, nodes: dict[str, Any], stats: dict[str, Any]) -> dict[str, Any]:
        blockers = []
        missing = [name for name in REQUIRED_NODES if not isinstance(nodes.get(name), dict)]
        if missing:
            blockers.append("Install/enable ComfyUI native nodes: " + ", ".join(missing))
        selected = {}
        for role, (node, field) in MODEL_INPUTS.items():
            available = choices(nodes, node, field)
            override_name = "ZOEANIMATION_COMFYUI_" + role.upper()
            override = self.env.get(override_name, "").strip()
            matching = [name for name in available if _model_matches(role, name)]
            if override:
                if override not in available:
                    blockers.append(f"{override_name} is not in ComfyUI's {field} inventory.")
                elif not _model_matches(role, override):
                    blockers.append(f"{override_name} must select the compatible Wan2.2 I2V-A14B / UMT5-XXL / Wan2.1 VAE / exact LightX2V pair.")
                else:
                    selected[role] = override
            elif len(matching) == 1:
                selected[role] = matching[0]
            elif len(matching) > 1:
                blockers.append(f"Set {override_name} to choose from multiple compatible model files.")
            else:
                blockers.append(f"ComfyUI is missing a compatible {role}; install it and set {override_name} if needed.")
        for node, field, required in (
            ("CLIPLoader", "type", "wan"), ("UNETLoader", "weight_dtype", "default"),
            ("KSamplerAdvanced", "sampler_name", "dpmpp_2m_sde"),
            ("KSamplerAdvanced", "scheduler", "sgm_uniform"),
        ):
            if node in nodes and required not in choices(nodes, node, field):
                blockers.append(f"ComfyUI {node} does not support {field}={required}.")
        if "SaveVideo" in nodes:
            format_spec = input_spec(nodes, "SaveVideo", "format")
            if format_spec and format_spec[0] == "COMFY_DYNAMICCOMBO_V3":
                options = format_spec[1].get("options", []) if len(format_spec) > 1 and isinstance(format_spec[1], dict) else []
                mp4 = next((item for item in options if item.get("key") == "mp4"), {})
                codec_spec = mp4.get("inputs", {}).get("required", {}).get("codec", [])
                codecs = codec_spec[1].get("options", []) if len(codec_spec) > 1 and isinstance(codec_spec[1], dict) else []
                if not any(item.get("key") == "h264" for item in codecs):
                    blockers.append("ComfyUI SaveVideo must support MP4 with H.264 encoding.")
            elif "mp4" not in choices(nodes, "SaveVideo", "format") or "h264" not in choices(nodes, "SaveVideo", "codec"):
                blockers.append("ComfyUI SaveVideo must support MP4 with H.264 encoding.")
        validator = shutil.which("ffprobe", path=self.env.get("PATH"))
        if validator is None:
            blockers.append("Install FFmpeg/ffprobe on the ZoeOS host to validate generated video artifacts.")
        tasks = ["text_to_video"] if not blockers else []
        if tasks and "LoadImage" in nodes:
            tasks.append("image_to_video")
        return {
            "ok": not blockers, "status": "ready" if not blockers else "needs_setup",
            "generation_ready": not blockers, "render_verified": False,
            "backend": "comfyui", "backend_url": self.backend_url,
            "profile_id": PROFILE_ID, "models": selected, "tasks": tasks,
            "nodes": {"required": list(REQUIRED_NODES), "missing": missing, "image_upload": "LoadImage" in nodes},
            "blockers": blockers, "artifact_validator": "ffprobe" if validator else None,
            "devices": [{"type": device.get("type"), "name": device.get("name"), "vram_total": device.get("vram_total")}
                        for device in stats.get("devices", []) if isinstance(device, dict)],
            "message": "ComfyUI advertises the required nodes and compatible model files; a render validates the actual weights and GPU."
                       if not blockers else "Animation needs setup: " + " ".join(blockers),
        }

    def health(self) -> dict[str, Any]:
        if not self.backend_url:
            return {"ok": False, "status": "unconfigured", "generation_ready": False,
                    "render_verified": False, "backend": "comfyui", "profile_id": PROFILE_ID,
                    "models": {}, "tasks": [], "blockers": ["Set ZOEANIMATION_COMFYUI_URL to your running ComfyUI service (for example http://127.0.0.1:8188)."],
                    "message": "Animation is not configured. Set ZOEANIMATION_COMFYUI_URL to connect your ComfyUI backend."}
        try:
            return self._readiness(*self._inventory())
        except AnimationError as exc:
            return self._error(exc, status="unavailable", generation_ready=False, render_verified=False, blockers=[str(exc)])
        except (TypeError, AttributeError, KeyError, IndexError):
            return self._error(AnimationError("invalid_backend_response", "ComfyUI returned an incompatible node inventory."), status="unavailable", generation_ready=False)

    def _error(self, exc: AnimationError, **extra: Any) -> dict[str, Any]:
        return {"ok": False, "status": "failed", "backend": "comfyui", "profile_id": PROFILE_ID,
                "error": exc.code, "message": str(exc), **exc.details, **extra}

    def _normalize(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise AnimationError("invalid_request", "Animation request must be an object.")
        prompt = payload.get("prompt", "")
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 10000:
            raise AnimationError("invalid_request", "Animation prompt must contain 1–10000 characters.")
        operation = payload.get("operation", "image_to_video" if payload.get("source_image") else "text_to_video")
        if operation not in ("image_to_video", "text_to_video"):
            raise AnimationError("invalid_request", "Choose image_to_video or text_to_video.")
        request = {"prompt": prompt.strip(), "operation": operation}
        for key, default, minimum, maximum in (
            ("width", 832, 256, 1920), ("height", 480, 256, 1920),
            ("frames", 81, 5, 241), ("seed", secrets.randbits(32), 0, 2**64 - 1),
        ):
            value = payload.get(key, default)
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise AnimationError("invalid_request", f"{key} must be an integer between {minimum} and {maximum}.")
            request[key] = value
        if request["width"] % 16 or request["height"] % 16:
            raise AnimationError("invalid_request", "Animation width and height must be multiples of 16.")
        if (request["frames"] - 1) % 4:
            raise AnimationError("invalid_request", "Animation frames must be 4n+1 (for example 81).")
        fps = payload.get("fps", 16)
        if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or not 1 <= fps <= 60:
            raise AnimationError("invalid_request", "fps must be between 1 and 60.")
        request["fps"] = fps
        negative = payload.get("negative_prompt", "")
        if not isinstance(negative, str) or len(negative) > 10000:
            raise AnimationError("invalid_request", "negative_prompt must be text with at most 10000 characters.")
        request["negative_prompt"] = negative
        source = payload.get("source_image")
        if operation == "image_to_video" and not source:
            raise AnimationError("invalid_request", "image_to_video requires an attached source image.")
        if operation == "text_to_video" and source:
            raise AnimationError("invalid_request", "Use image_to_video when supplying a source image.")
        request["source_image"] = source
        return request

    def _source_bytes(self, source: Any) -> tuple[bytes, str, dict[str, Any]]:
        if not isinstance(source, dict) or not isinstance(source.get("path"), (str, Path)):
            raise AnimationError("invalid_source", "Source images must come from ZoeOS's chat upload store.")
        path = Path(source["path"]).resolve()
        if not path.is_relative_to(self.uploads_root.resolve()) or not path.is_file():
            raise AnimationError("invalid_source", "Source image is outside ZoeOS's chat upload store or no longer exists.")
        try:
            if not 0 < path.stat().st_size <= MAX_IMAGE_BYTES:
                raise AnimationError("invalid_source", "Source image must be at most 50 MiB.")
            with path.open("rb") as handle:
                data = handle.read(MAX_IMAGE_BYTES + 1)
        except OSError:
            raise AnimationError("invalid_source", "Source image could not be read.") from None
        if len(data) > MAX_IMAGE_BYTES:
            raise AnimationError("invalid_source", "Source image must be at most 50 MiB.")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            extension, content_type = ".png", "image/png"
        elif data.startswith(b"\xff\xd8\xff"):
            extension, content_type = ".jpg", "image/jpeg"
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            extension, content_type = ".webp", "image/webp"
        else:
            raise AnimationError("invalid_source", "Animation source must be an attached PNG, JPEG, or WebP image.")
        metadata = {"attachment_id": source.get("attachment_id", source.get("id")),
                    "content_type": content_type, "sha256": hashlib.sha256(data).hexdigest()}
        return data, extension, metadata

    def _upload_image(self, data: bytes, extension: str) -> str:
        boundary = "zoeanimation" + secrets.token_hex(16)
        filename = secrets.token_hex(16) + extension
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\n"
                "Content-Type: application/octet-stream\r\n\r\n").encode() + data
        body += (f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n"
                 f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\nfalse\r\n--{boundary}--\r\n").encode()
        try:
            result = json.loads(self._request("/upload/image", data=body, content_type=f"multipart/form-data; boundary={boundary}"))
        except (ValueError, UnicodeDecodeError):
            raise AnimationError("invalid_backend_response", "ComfyUI returned an invalid image upload response.") from None
        if not isinstance(result, dict) or result.get("type", "input") != "input":
            raise AnimationError("invalid_backend_response", "ComfyUI did not accept the uploaded input image.")
        name, subfolder = _safe_backend_file(result.get("name"), result.get("subfolder", ""))
        return str(PurePosixPath(subfolder) / name)

    def _wait_for_result(self, prompt_id: str) -> dict[str, Any]:
        duration = self._setting("ZOEANIMATION_JOB_TIMEOUT", 1800, 0.01, 86400)
        interval = self._setting("ZOEANIMATION_POLL_INTERVAL", 1, 0.01, 10)
        deadline = time.monotonic() + duration
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AnimationError("job_timeout", "Animation is still queued or running in ComfyUI. The job was not cancelled; check ComfyUI history using the prompt ID.", prompt_id=prompt_id, status="pending")
            history = self._json("/history/" + quote(prompt_id, safe=""), timeout=min(remaining, self._setting("ZOEANIMATION_HTTP_TIMEOUT", 15, 0.1, 120)))
            entry = history.get(prompt_id)
            if entry is not None:
                if not isinstance(entry, dict):
                    raise AnimationError("invalid_backend_response", "ComfyUI returned an invalid history entry.", prompt_id=prompt_id)
                status = entry.get("status", {})
                if not isinstance(status, dict):
                    raise AnimationError("invalid_backend_response", "ComfyUI returned an invalid job status.", prompt_id=prompt_id)
                if status.get("status_str") == "error" or any(
                    isinstance(message, list) and message and message[0] in ("execution_error", "execution_interrupted")
                    for message in status.get("messages", [])
                ):
                    raise AnimationError("execution_failed", "ComfyUI failed to render the animation. Inspect its execution history for the model or GPU error.", prompt_id=prompt_id)
                if status.get("completed") is True or (entry.get("outputs") and not status):
                    return entry
            time.sleep(min(interval, max(0, deadline - time.monotonic())))

    def _output_file(self, history: dict[str, Any]) -> tuple[str, str]:
        output = history.get("outputs", {}).get("15", {})
        if not isinstance(output, dict):
            raise AnimationError("invalid_artifact", "ComfyUI did not return the SaveVideo output.")
        for field in ("images", "videos", "gifs"):
            for item in output.get(field, []):
                if not isinstance(item, dict) or item.get("type") != "output":
                    continue
                filename, subfolder = _safe_backend_file(item.get("filename"), item.get("subfolder", ""))
                if filename.lower().endswith(".mp4"):
                    return filename, subfolder
        raise AnimationError("invalid_artifact", "ComfyUI completed without a saved MP4 video.")

    def _validate_video(self, path: Path, request: dict[str, Any]) -> dict[str, Any]:
        with path.open("rb") as handle:
            header = handle.read(32)
        if len(header) < 12 or header[4:8] != b"ftyp" or struct.unpack(">I", header[:4])[0] < 12:
            raise AnimationError("invalid_artifact", "ComfyUI's saved file is not an MP4 container.")
        probe = shutil.which("ffprobe", path=self.env.get("PATH"))
        if not probe:
            raise AnimationError("artifact_validation_unavailable", "FFmpeg/ffprobe is required to validate generated video artifacts.")
        try:
            result = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream=codec_type,codec_name,width,height,nb_frames:format=format_name,duration",
                                     "-of", "json", str(path)], capture_output=True, text=True, timeout=30, check=False)
            metadata = json.loads(result.stdout)
            stream = metadata.get("streams", [])[0]
            duration = float(metadata.get("format", {}).get("duration", "0"))
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, IndexError, TypeError):
            raise AnimationError("invalid_artifact", "The generated MP4 could not be validated as a video.") from None
        if result.returncode != 0 or stream.get("codec_type") != "video" or stream.get("codec_name") != "h264" or not math.isfinite(duration) or duration <= 0:
            raise AnimationError("invalid_artifact", "The generated MP4 does not contain a valid H.264 video stream.")
        if (stream.get("width"), stream.get("height")) != (request["width"], request["height"]):
            raise AnimationError("invalid_artifact", "The generated video dimensions differ from the request.")
        if stream.get("nb_frames") not in (None, "N/A") and str(stream["nb_frames"]) != str(request["frames"]):
            raise AnimationError("invalid_artifact", "The generated video frame count differs from the request.")
        return {"codec": "h264", "width": stream["width"], "height": stream["height"],
                "duration_seconds": duration, "frames": stream.get("nb_frames"), "validator": "ffprobe"}

    def execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        scope = (self.activity_bus.activity_scope("animation", owner_authorized=True)
                 if self.activity_bus is not None else nullcontext())
        with scope:
            return self._execute(payload)

    def _execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        prompt_id = None
        temporary = None
        artifact = None
        manifest_temporary = None
        completed = False
        try:
            request = self._normalize(payload)
            source_data = None
            source_metadata = None
            if request["source_image"]:
                source_data = self._source_bytes(request["source_image"])
            if not self.backend_url:
                return self.health()
            nodes, stats = self._inventory()
            readiness = self._readiness(nodes, stats)
            if not readiness["ok"]:
                return readiness
            if request["operation"] not in readiness["tasks"]:
                raise AnimationError("missing_image_node", "ComfyUI's native LoadImage node is required for image_to_video.")
            uploaded = None
            if source_data:
                data, extension, source_metadata = source_data
                uploaded = self._upload_image(data, extension)
            artifact_id = secrets.token_hex(16)
            graph = build_workflow(request, readiness["models"], nodes, "ZoeOS/" + artifact_id, uploaded)
            queued = self._json("/prompt", {"prompt": graph, "client_id": "zoeos-" + secrets.token_hex(16)})
            if queued.get("error") or queued.get("node_errors") or not isinstance(queued.get("prompt_id"), str) or not queued["prompt_id"]:
                raise AnimationError("queue_rejected", "ComfyUI rejected the Wan workflow. Check node compatibility and model files in ComfyUI.")
            prompt_id = queued["prompt_id"]
            history = self._wait_for_result(prompt_id)
            filename, subfolder = self._output_file(history)
            query = urlencode({"filename": filename, "subfolder": subfolder, "type": "output"})
            video = self._request("/view?" + query, limit=MAX_VIDEO_BYTES)
            self.artifacts_root.mkdir(parents=True, exist_ok=True)
            artifact = self.artifacts_root / (artifact_id + ".mp4")
            temporary = self.artifacts_root / (artifact_id + ".part")
            with temporary.open("xb") as handle:
                handle.write(video)
            validation = self._validate_video(temporary, request)
            provenance = {"schema": "zoeos.animation.comfyui.v1", "profile_id": PROFILE_ID,
                          "source_bucket": SOURCE_BUCKET, "backend": "comfyui", "prompt_id": prompt_id,
                          "models": readiness["models"], "operation": request["operation"],
                          "seed": request["seed"], "steps": 4, "cfg": 1.0, "lora_strength": 1.0,
                          "sampler": "dpmpp_2m_sde", "scheduler": "sgm_uniform",
                          "source_image": source_metadata, "sha256": hashlib.sha256(video).hexdigest(),
                          "size_bytes": len(video), "video_validation": validation,
                          "workflow_sha256": hashlib.sha256(json.dumps(graph, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                          "render_verified": True}
            temporary.replace(artifact)
            result = {"ok": True, "status": "completed", "backend": "comfyui", "profile_id": PROFILE_ID,
                      "message": "Animation rendered successfully.", "artifact_id": artifact_id,
                      "artifact_path": str(artifact), "content_type": "video/mp4", "filename": artifact.name,
                      "prompt_id": prompt_id, "provenance": provenance}
            manifest = self.artifacts_root / (artifact_id + ".json")
            manifest_temporary = self.artifacts_root / (artifact_id + ".json.part")
            with manifest_temporary.open("x", encoding="utf-8") as handle:
                json.dump(result, handle, indent=2)
            manifest_temporary.replace(manifest)
            completed = True
            return result
        except AnimationError as exc:
            return self._error(exc, **({"prompt_id": prompt_id} if prompt_id else {}))
        except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
            return self._error(AnimationError("execution_error", "Animation could not finish. Check the backend and ZoeOS runtime directory."), **({"prompt_id": prompt_id} if prompt_id else {}))
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            if manifest_temporary is not None:
                manifest_temporary.unlink(missing_ok=True)
            if artifact is not None and not completed:
                artifact.unlink(missing_ok=True)

    def artifact_path(self, artifact_id: str) -> Path | None:
        """Resolve a completed, registered artifact without accepting filesystem paths."""
        if not isinstance(artifact_id, str) or not ID_PATTERN.fullmatch(artifact_id):
            return None
        artifact = self.artifacts_root / (artifact_id + ".mp4")
        manifest = self.artifacts_root / (artifact_id + ".json")
        try:
            if not artifact.is_file() or artifact.resolve().parent != self.artifacts_root.resolve() or manifest.resolve().parent != self.artifacts_root.resolve():
                return None
            metadata = json.loads(manifest.read_text(encoding="utf-8"))
            if metadata.get("ok") is not True or metadata.get("artifact_id") != artifact_id or metadata.get("provenance", {}).get("render_verified") is not True:
                return None
            if artifact.stat().st_size != metadata["provenance"]["size_bytes"]:
                return None
            return artifact
        except (OSError, ValueError, TypeError, KeyError):
            return None
