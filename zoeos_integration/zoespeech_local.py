"""ZoeSpeech v0.1: local Whisper inference, with explicit model provisioning."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import threading
from zoeos_integration import zoespeech_speaker, zoespeech_onnx, zoespeech_prosody, zoespeech_vocabulary
from zoeos_integration import zoespeech_isolation

VERSION = "0.1.0"
SAMPLE_RATE = 16000
MAX_SECONDS = 60
_LOCK = threading.Lock()
_MODEL = None
_MODEL_KEY = None


def configuration():
    model = os.environ.get("ZOEOS_LOCAL_WHISPER_MODEL", "base.en")
    allowed = {"tiny.en", "base.en", "small.en", "medium.en", "turbo"}
    checkpoint = Path(os.environ.get("ZOEOS_WHISPER_CACHE", "~/.cache/whisper")).expanduser() / (model + ".pt")
    ready = (model in allowed and checkpoint.is_file() and
             importlib.util.find_spec("whisper") is not None and
             shutil.which("ffmpeg") is not None)
    backend = os.environ.get("ZOEOS_LOCAL_SPEECH_BACKEND", "whisper")
    if backend == "onnx":
        directory = os.environ.get("ZOEOS_WHISPER_ONNX_DIR", "")
        checkpoint = Path(directory).expanduser()
        ready = zoespeech_onnx.prerequisites(directory) and shutil.which("ffmpeg") is not None
    elif backend != "whisper":
        ready = False
    speaker = zoespeech_speaker.configuration()
    ready = ready and (not speaker["enabled"] or speaker["configured"])
    isolation = zoespeech_isolation.configuration(speaker)
    ready = ready and (not isolation["enabled"] or isolation["configured"])
    return {"enabled": True, "configured": bool(ready), "speaker_filter": speaker, "target_isolation": isolation,
            "model": model if model in allowed else None,
            "provider": "zoespeech_local", "language": "en", "version": VERSION,
            "checkpoint": checkpoint, "backend": backend,
            "vocabulary_context_available": zoespeech_vocabulary.available(backend)}


def transcribe(audio, *, include_prosody=False, vocabulary_context=False, learned_terms=()):
    # Admit one request before configuration, decoding or isolation. No queue.
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError("local_whisper_busy")
    try:
        return _transcribe_admitted(audio, include_prosody, vocabulary_context, learned_terms)
    finally:
        _LOCK.release()


def _transcribe_admitted(audio, include_prosody, vocabulary_context, learned_terms):
    global _MODEL, _MODEL_KEY
    config = configuration()
    if not config["configured"]:
        raise RuntimeError("local_whisper_not_configured")
    # Decode stdin to bounded mono PCM; restrict protocols to avoid external input fetches.
    try:
        decoded = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "pipe",
             "-i", "pipe:0", "-t", str(MAX_SECONDS + 1), "-vn", "-sn", "-dn",
             "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "pipe:1"],
            input=audio, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=30, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("local_audio_decode_failed") from None
    if not decoded or len(decoded) > MAX_SECONDS * SAMPLE_RATE * 2 or len(decoded) % 2:
        raise RuntimeError("local_audio_duration_invalid")
    decoded = zoespeech_isolation.isolate(decoded)
    zoespeech_speaker.match(decoded)
    try:
        import numpy as np
        backend = config["backend"]
        key = (backend, str(config["checkpoint"].resolve()))
        if _MODEL is None or key != _MODEL_KEY:
            _MODEL = _MODEL_KEY = None
            # Passing an existing checkpoint path prevents model downloads at inference time.
            if backend == "onnx":
                _MODEL = zoespeech_onnx.OnnxWhisper(key[1])
            else:
                import whisper
                _MODEL = whisper.load_model(key[1], device="cpu")
            _MODEL_KEY = key
        pcm = np.frombuffer(decoded, dtype="<i2").astype(np.float32) / 32768.0
        options = zoespeech_vocabulary.decoder_options(backend, vocabulary_context, learned_terms=learned_terms)
        result = _MODEL.transcribe(pcm, **options)
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise RuntimeError("local_whisper_invalid_response")
        response = {"ok": True, "text": result["text"].strip(), "model": config["model"],
                    "provider": "zoespeech_local", "version": VERSION}
        if "initial_prompt" in options:
            response["vocabulary_context_used"] = True
        if include_prosody and zoespeech_prosody.enabled() and response["text"]:
            try:
                response["prosody"] = zoespeech_prosody.analyse(decoded,response["text"])
            except Exception:
                pass  # Optional descriptors must never break a transcript.
        return response
    except Exception:
        # Never reuse a decoder after an uncertain inference outcome.
        _MODEL = _MODEL_KEY = None
        raise RuntimeError("local_whisper_inference_failed") from None
