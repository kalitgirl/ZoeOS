"""Opt-in, local openWakeWord inference, one bounded foreground session."""
import importlib.util
import math
import os
from pathlib import Path
import secrets
import threading
import time

FRAME = 1280
MAX_FRAMES = 4
TTL = 310
_LOCK = threading.Lock()
_INFERENCE = threading.Lock()
_ACTIVE = None
_CACHE = None


def configuration():
    selected = os.environ.get("ZOEOS_WAKE_BACKEND", "whisper").lower()
    if selected == "mfcc_onnx":
        from zoeos_integration import zoespeech_mfcc_wake as mfcc, zoespeech_local
        ready = (os.environ.get("ZOEOS_TRANSCRIPTION_PROVIDER", "").lower() == "local"
                 and os.environ.get("ZOEOS_LOCAL_LIVE", "1") != "0"
                 and mfcc.trusted(mfcc.model_path())
                 and all(importlib.util.find_spec(n) is not None for n in ("cv2", "numpy", "scipy"))
                 and zoespeech_local.configuration()["configured"])
        return {"requested": True, "configured": bool(ready), "backend": "mfcc_onnx",
                "threshold": mfcc.THRESHOLD, "experimental": True, "local_confirmation": True}
    if selected not in {"whisper", "keyword"}:
        return {"requested": True, "configured": False, "backend": "invalid", "threshold": None}
    enabled = selected == "keyword"
    directory = Path(os.environ.get("ZOEOS_WAKE_MODELS", "~/.local/share/zoespeech/wake")).expanduser()
    try:
        threshold = float(os.environ.get("ZOEOS_WAKE_THRESHOLD", "0.65"))
    except ValueError:
        threshold = math.nan
    ready = enabled and 0.1 <= threshold <= 1 and all(
        (directory / name).is_file() for name in ("hey_zoe.onnx", "melspectrogram.onnx", "embedding_model.onnx"))
    if ready:
        ready = all(importlib.util.find_spec(name) is not None for name in ("openwakeword", "onnxruntime", "numpy"))
    return {"requested": enabled, "configured": bool(ready), "backend": "openwakeword",
            "threshold": threshold if math.isfinite(threshold) else None}


class WakeError(Exception):
    pass


class Gate:
    def __init__(self, threshold):
        self.threshold = threshold
        self.frames = 0
        self.streak = 0
        self.fired = False

    def push(self, score):
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise WakeError("wake_invalid_score")
        self.frames += 1
        if self.fired or self.frames <= 12:
            return False
        self.streak = self.streak + 1 if score >= self.threshold else 0
        self.fired = self.streak >= 2
        return self.fired


def _model():
    global _CACHE
    directory = Path(os.environ.get("ZOEOS_WAKE_MODELS", "~/.local/share/zoespeech/wake")).expanduser().resolve()
    paths = [directory / name for name in ("hey_zoe.onnx", "melspectrogram.onnx", "embedding_model.onnx")]
    key = tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in paths)
    if _CACHE is None or _CACHE[0] != key:
        from openwakeword.model import Model
        model = Model(wakeword_models=[str(paths[0])], inference_framework="onnx",
                      melspec_model_path=str(paths[1]), embedding_model_path=str(paths[2]))
        _CACHE = (key, model)
    model = _CACHE[1]
    model.reset()
    return model


def _clear():
    global _ACTIVE, _CACHE
    if _ACTIVE:
        _ACTIVE["timer"].cancel()
    _ACTIVE = None
    # Drop model state including raw audio/feature history on all terminal paths.
    _CACHE = None


def _expire(sid):
    with _LOCK:
        if _ACTIVE and secrets.compare_digest(sid, _ACTIVE["id"]):
            _clear()


def start():
    global _ACTIVE
    config = configuration()
    if not config["configured"]:
        raise WakeError("wake_not_configured")
    with _LOCK:
        if _INFERENCE.locked() or (_ACTIVE and time.monotonic() < _ACTIVE["expires"]):
            raise WakeError("wake_busy")
        _clear()
        try:
            if config["backend"] == "mfcc_onnx":
                from zoeos_integration import zoespeech_mfcc_wake as mfcc
                model = mfcc.load()
            else:
                model = _model()
        except Exception:
            raise WakeError("wake_model_unavailable") from None
        sid = secrets.token_urlsafe(24)
        timer = threading.Timer(TTL, _expire, args=(sid,))
        timer.daemon = True
        _ACTIVE = {"id": sid, "expires": time.monotonic()+TTL,
                   "sequence": 0, "model": model, "backend": config["backend"], "gate": Gate(config["threshold"]), "timer": timer}
        timer.start()
        return {"ok": True, "session_id": _ACTIVE["id"], "rate": 16000, "frame": FRAME}


def _session(sid):
    global _ACTIVE
    if _ACTIVE and time.monotonic() >= _ACTIVE["expires"]:
        _clear()
    if not _ACTIVE or not isinstance(sid, str) or not secrets.compare_digest(sid, _ACTIVE["id"]):
        raise WakeError("wake_session_not_found")
    return _ACTIVE


def append(sid, sequence, audio):
    if not audio or len(audio) % (FRAME*2) or len(audio) > FRAME*2*MAX_FRAMES:
        raise WakeError("wake_invalid_pcm")
    with _LOCK:
        session = _session(sid)
        if type(sequence) is not int or sequence != session["sequence"]:
            raise WakeError("wake_sequence_mismatch")
        config = configuration()
        if not config["configured"] or config["backend"] != session["backend"]:
            _clear()
            raise WakeError("wake_not_configured")
        if not _INFERENCE.acquire(blocking=False):
            raise WakeError("wake_busy")
    # Never hold the session lock while potentially slow local inference runs.
    # Cancellation/expiry can invalidate the session immediately; the in-flight
    # inference owns its local model reference until it returns.
    try:
        try:
            import numpy as np
            detected = False
            for offset in range(0, len(audio), FRAME*2):
                with _LOCK:
                    if _session(sid) is not session:
                        raise WakeError("wake_session_not_found")
                frame = np.frombuffer(audio[offset:offset+FRAME*2], dtype="<i2").astype(np.int16, copy=False)
                if session["backend"] == "mfcc_onnx":
                    detected = session["model"].push(frame)
                else:
                    prediction = session["model"].predict(frame)
                    detected = session["gate"].push(float(prediction["hey_zoe"]))
                if detected:
                    break
        except WakeError:
            with _LOCK:
                if _ACTIVE is session:
                    _clear()
            raise
        except Exception:
            with _LOCK:
                if _ACTIVE is session:
                    _clear()
            raise WakeError("wake_inference_failed") from None
        with _LOCK:
            if _session(sid) is not session:
                raise WakeError("wake_session_not_found")
            config = configuration()
            if not config["configured"] or config["backend"] != session["backend"]:
                _clear()
                raise WakeError("wake_not_configured")
            if detected:
                _clear()
                return {"ok": True, "wake": True, "next_sequence": sequence+1}
            session["sequence"] += 1
            return {"ok": True, "wake": False, "next_sequence": session["sequence"]}
    finally:
        _INFERENCE.release()


def cancel(sid):
    global _ACTIVE
    with _LOCK:
        _session(sid)
        _clear()
        return {"ok": True}
