"""Opt-in, server-side OpenAI file transcription (no audio persistence)."""
import io
from contextlib import nullcontext
import wave
import json
import os
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

from zoeos_integration import zoespeech_local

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
    provider = os.environ.get("ZOEOS_TRANSCRIPTION_PROVIDER", "local").lower()
    if provider == "local":
        local = zoespeech_local.configuration()
        return {**{k: v for k, v in local.items() if k != "checkpoint"}, "max_bytes": MAX_AUDIO_BYTES, "live": os.environ.get("ZOEOS_LOCAL_LIVE", "1") != "0"}
    if provider not in {"cloud", "browser"}:
        return {"enabled": True, "configured": False, "provider": "invalid",
                "model": None, "language": "en", "max_bytes": MAX_AUDIO_BYTES}
    enabled = os.environ.get("ZOEOS_CLOUD_TRANSCRIPTION", "").lower() in {"1", "true", "yes"}
    model = os.environ.get("ZOEOS_TRANSCRIPTION_MODEL", "gpt-transcribe")
    enabled = enabled and provider == "cloud" and os.environ.get("ZOEOS_ALLOW_PAID_SPEECH", "") == "1"
    ready = enabled and model in MODELS and bool(os.environ.get("OPENAI_API_KEY", "").strip())
    return {"enabled": enabled, "configured": ready, "model": model if model in MODELS else None,
            "provider": "openai", "language": "en", "max_bytes": MAX_AUDIO_BYTES}


def _local_error(exc):
    code = str(exc)
    if code in {"local_whisper_busy", "speaker_filter_busy"}:
        status = 409
    elif code in {"speaker_not_matched", "speaker_audio_too_short"}:
        status = 422
    elif code in {"local_audio_decode_failed", "local_audio_duration_invalid"}:
        status = 400
    else:
        status = 503
    return TranscriptionError(code, status)


def transcribe(audio, content_type, *, opener=None, activity_bus=None):
    scope = (activity_bus.activity_scope("microphone", owner_authorized=True)
             if activity_bus is not None else nullcontext())
    with scope:
        return _transcribe(audio, content_type, opener=opener)


def _transcribe(audio, content_type, *, opener=None):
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
    if config["provider"] == "zoespeech_local":
        try:
            return zoespeech_local.transcribe(audio)
        except RuntimeError as exc:
            raise _local_error(exc) from None
    filename, mime = fmt
    boundary = "zoeos-" + uuid.uuid4().hex
    prefix = b""
    language_field = "languages[]" if config["model"] == "gpt-transcribe" else "language"
    for name, value in (("model", config["model"]), (language_field, "en")):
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

def transcribe_local_window(audio, *, vocabulary_context=False, learned_terms=(), activity_bus=None):
    scope = (activity_bus.activity_scope("microphone", owner_authorized=True)
             if activity_bus is not None else nullcontext())
    with scope:
        return _transcribe_local_window(audio, vocabulary_context=vocabulary_context,
                                        learned_terms=learned_terms)


def _transcribe_local_window(audio, *, vocabulary_context=False, learned_terms=()):
    """Validate a standalone mono PCM window; never route to the cloud."""
    config = configuration()
    if config.get("provider") != "zoespeech_local" or not config.get("configured"):
        raise TranscriptionError("local_live_not_configured", 503)
    try:
        with wave.open(io.BytesIO(audio), "rb") as source:
            rate, frames = source.getframerate(), source.getnframes()
            if (source.getnchannels() != 1 or source.getsampwidth() != 2
                    or not 8000 <= rate <= 192000 or not 0 < frames <= 4 * rate
                    or len(source.readframes(frames)) != frames * 2):
                raise ValueError("invalid_live_pcm")
    except (wave.Error, EOFError, ValueError):
        raise TranscriptionError("invalid_live_pcm", 400) from None
    try:
        from zoeos_integration import zoespeech_prosody
        options = {}
        if zoespeech_prosody.enabled():
            options["include_prosody"] = True
        if vocabulary_context is True:
            options["vocabulary_context"] = True
            if learned_terms:
                options["learned_terms"] = learned_terms
        return zoespeech_local.transcribe(audio, **options)
    except RuntimeError as exc:
        raise _local_error(exc) from None
