"""Opt-in, server-side OpenAI file transcription (no audio persistence)."""
import json
import os
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_AUDIO_BYTES = 24_000_000
ENDPOINT = "https://api.openai.com/v1/audio/transcriptions"
MODELS = {"gpt-transcribe", "whisper-1"}
FORMATS = {
    "audio/webm": ("recording.webm", "audio/webm"),
    "audio/mp4": ("recording.mp4", "audio/mp4"),
    "audio/m4a": ("recording.m4a", "audio/mp4"),
    "audio/ogg": ("recording.ogg", "audio/ogg"),
    "audio/wav": ("recording.wav", "audio/wav"),
    "audio/x-wav": ("recording.wav", "audio/wav"),
    "audio/mpeg": ("recording.mp3", "audio/mpeg"),
    "audio/flac": ("recording.flac", "audio/flac"),
}


class TranscriptionError(Exception):
    def __init__(self, code, status):
        super().__init__(code)
        self.code, self.status = code, status


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configuration():
    enabled = os.environ.get("ZOEOS_CLOUD_TRANSCRIPTION", "").lower() in {"1", "true", "yes"}
    model = os.environ.get("ZOEOS_TRANSCRIPTION_MODEL", "gpt-transcribe")
    ready = enabled and model in MODELS and bool(os.environ.get("OPENAI_API_KEY", "").strip())
    return {"enabled": enabled, "configured": ready, "model": model if model in MODELS else None,
            "provider": "openai", "language": "en", "max_bytes": MAX_AUDIO_BYTES}


def transcribe(audio, content_type, *, opener=None):
    config = configuration()
    if not config["configured"]:
        raise TranscriptionError("transcription_not_configured", 503)
    if not audio:
        raise TranscriptionError("empty_audio", 400)
    if len(audio) > MAX_AUDIO_BYTES:
        raise TranscriptionError("audio_too_large", 413)
    fmt = FORMATS.get(content_type.split(";", 1)[0].strip().lower())
    if not fmt:
        raise TranscriptionError("unsupported_audio_type", 415)
    filename, mime = fmt
    boundary = "zoeos-" + uuid.uuid4().hex
    prefix = b""
    for name, value in (("model", config["model"]), ("language", "en")):
        prefix += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
                   f'\r\n\r\n{value}\r\n').encode()
    prefix += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"'
               f'\r\nContent-Type: {mime}\r\n\r\n').encode()
    body = prefix + audio + f"\r\n--{boundary}--\r\n".encode()
    request = Request(ENDPOINT, data=body, method="POST", headers={
        "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"].strip(),
        "Content-Type": "multipart/form-data; boundary=" + boundary,
        "Accept": "application/json",
    })
    try:
        with (opener or build_opener(_NoRedirect())).open(request, timeout=60) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise TranscriptionError("transcription_response_too_large", 502)
        result = json.loads(raw)
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise TranscriptionError("invalid_transcription_response", 502)
    except HTTPError as exc:
        code = {401: "provider_authentication_failed", 403: "provider_access_denied",
                429: "provider_rate_limited", 400: "provider_rejected_audio"}.get(exc.code, "provider_request_failed")
        raise TranscriptionError(code, 429 if exc.code == 429 else 502) from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise TranscriptionError("transcription_provider_unavailable", 502) from None
    return {"ok": True, "text": result["text"].strip(), "model": config["model"], "provider": "openai"}
