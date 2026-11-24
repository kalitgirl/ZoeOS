"""Host-only GPT-Live-Transcribe transport, one bounded manual-commit turn."""
import base64
import importlib.util
import json
import os
import secrets
import threading
import time

URL = "wss://api.openai.com/v1/realtime?intent=transcription"
RATE = 24000
MAX_BYTES = RATE * 2 * 60
MAX_CHUNK = RATE * 2
TTL = 150
_GATE = threading.Lock()
_ACTIVE = None


class LiveError(Exception):
    pass


def configured():
    return (os.environ.get("ZOEOS_TRANSCRIPTION_PROVIDER", "").lower() == "cloud_live"
            and os.environ.get("ZOEOS_CLOUD_TRANSCRIPTION", "").lower() in {"1", "true", "yes"}
            and bool(os.environ.get("OPENAI_API_KEY", "").strip())
            and importlib.util.find_spec("websocket") is not None)


def session_update():
    return {"type": "session.update", "session": {"type": "transcription",
            "audio": {"input": {"format": {"type": "audio/pcm", "rate": RATE},
            "transcription": {"model": "gpt-live-transcribe", "languages": ["en"],
                              "keywords": ["ZoeOS", "ZoeSpeech", "ZoeVoiceGen"], "delay": "low"},
            "turn_detection": None}}}}


class Session:
    def __init__(self, socket):
        self.socket = socket
        self.id = secrets.token_urlsafe(24)
        self.lock = threading.RLock()
        self.ready = threading.Event()
        self.closed = False
        self.error = None
        self.deadline = time.monotonic() + TTL
        self.bytes = 0
        self.sequence = 0
        self.committing = False
        self.item = None
        self.partials = {}
        self.completed = {}
        self.timer = threading.Timer(TTL, self.close)
        self.timer.daemon = True

    def begin(self):
        self.socket.send(json.dumps(session_update()))
        self.socket.settimeout(1)
        self.timer.start()
        threading.Thread(target=self.receive, daemon=True).start()

    def event(self, event):
        with self.lock:
            kind, item = event.get("type"), event.get("item_id")
            if kind == "session.updated":
                self.ready.set()
            elif kind in {"error", "conversation.item.input_audio_transcription.failed"}:
                self.error = "live_provider_failed"
                self.ready.set()
            elif kind == "input_audio_buffer.committed" and self.committing:
                if isinstance(item, str):
                    self.item = item
            elif isinstance(item, str) and len(item) <= 256:
                if kind == "conversation.item.input_audio_transcription.delta":
                    delta = event.get("delta")
                    if isinstance(delta, str) and (item in self.partials or len(self.partials) < 4):
                        self.partials[item] = (self.partials.get(item, "") + delta)[:20000]
                elif kind == "conversation.item.input_audio_transcription.completed":
                    text = event.get("transcript")
                    if isinstance(text, str) and (item in self.completed or len(self.completed) < 4):
                        self.completed[item] = text[:20000]

    def receive(self):
        from websocket import WebSocketTimeoutException
        try:
            while not self.closed and time.monotonic() < self.deadline:
                try:
                    raw = self.socket.recv()
                except WebSocketTimeoutException:
                    continue
                if not raw or len(raw) > 1_000_000:
                    break
                event = json.loads(raw)
                if isinstance(event, dict):
                    self.event(event)
                if self.error or self.status()["final"]:
                    break
        except Exception:
            pass
        finally:
            with self.lock:
                if self.item not in self.completed and not self.closed:
                    self.error = self.error or "live_connection_closed"
                self.ready.set()
            self.close()

    def status(self):
        with self.lock:
            final = self.item is not None and self.item in self.completed
            partial = self.partials.get(self.item, "") if self.item else next(iter(self.partials.values()), "")
            return {"ok": not bool(self.error), "text": self.completed[self.item] if final else partial,
                    "final": final, "closed": self.closed, "error": self.error,
                    "next_sequence": self.sequence}

    def append(self, audio, sequence):
        with self.lock:
            if self.closed or self.committing or self.error or not self.ready.is_set():
                raise LiveError("live_session_not_recording")
            if type(sequence) is not int or sequence != self.sequence:
                raise LiveError("live_sequence_mismatch")
            if not audio or len(audio) % 2 or len(audio) > MAX_CHUNK or self.bytes + len(audio) > MAX_BYTES:
                raise LiveError("live_audio_limit")
            self.socket.send(json.dumps({"type": "input_audio_buffer.append",
                                         "audio": base64.b64encode(audio).decode("ascii")}))
            self.bytes += len(audio)
            self.sequence += 1
            return self.status()

    def commit(self):
        with self.lock:
            if self.closed or self.error:
                if self.status()["final"]:
                    return self.status()
                raise LiveError("live_session_not_recording")
            if not self.committing:
                if self.bytes < RATE * 2 // 10:
                    raise LiveError("live_audio_too_short")
                self.committing = True
                self.socket.send(json.dumps({"type": "input_audio_buffer.commit"}))
            return self.status()

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.ready.set()
            self.timer.cancel()
        try:
            self.socket.close(timeout=1)
        except Exception:
            pass


def start():
    global _ACTIVE
    if not configured():
        raise LiveError("live_cloud_not_configured")
    with _GATE:
        if _ACTIVE and not _ACTIVE.closed:
            raise LiveError("live_session_busy")
        session = None
        try:
            from websocket import create_connection
            socket = create_connection(URL, header=["Authorization: Bearer " + os.environ["OPENAI_API_KEY"].strip()],
                                       timeout=10, enable_multithread=True, redirect_limit=0)
            session = Session(socket)
            _ACTIVE = session
            session.begin()
            if not session.ready.wait(10) or session.error or session.closed:
                raise LiveError("live_session_setup_failed")
            return {"ok": True, "session_id": session.id, "rate": RATE}
        except Exception:
            if session:
                session.close()
            raise LiveError("live_session_setup_failed") from None


def get(session_id):
    with _GATE:
        session = _ACTIVE
        if not isinstance(session_id, str) or not session or not secrets.compare_digest(session_id, session.id):
            raise LiveError("live_session_not_found")
        if time.monotonic() >= session.deadline:
            session.close()
            raise LiveError("live_session_expired")
        return session
