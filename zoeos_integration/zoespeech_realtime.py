"""Experimental GPT-Live-Transcribe WebSocket bridge, one bounded owner session."""
import base64
import binascii
import importlib.util
import json
import os
import secrets
import threading
import time

from zoeos_integration.transcription import TranscriptionError

URL = "wss://api.openai.com/v1/realtime?intent=transcription"
MAX_PCM_BYTES = 60 * 24000 * 2
MAX_CHUNK_BYTES = 24000 * 2
_LOCK = threading.Lock()
_SESSION = None


def requested():
    return (os.environ.get("ZOEOS_TRANSCRIPTION_PROVIDER", "local").lower() == "cloud"
            and os.environ.get("ZOEOS_CLOUD_TRANSCRIPTION", "").lower() in {"1", "true", "yes"}
            and os.environ.get("ZOEOS_CLOUD_LIVE", "").lower() in {"1", "true", "yes"}
            and os.environ.get("ZOEOS_ALLOW_PAID_SPEECH", "") == "1")


def configured():
    return (requested()
            and bool(os.environ.get("OPENAI_API_KEY", "").strip())
            and importlib.util.find_spec("websocket") is not None)


class Session:
    def __init__(self, socket):
        self.id = secrets.token_urlsafe(24)
        self.socket = socket
        self.lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.partial = ""
        self.final = None
        self.error = None
        self.ready = False
        self.committed = False
        self.closed = False
        self.count = 0
        self.next_seq = 0
        self.timer = threading.Timer(90, self.expire)
        self.timer.daemon = True

    def begin(self):
        self.send({"type": "session.update", "session": {"type": "transcription",
                   "audio": {"input": {"format": {"type": "audio/pcm", "rate": 24000},
                   "transcription": {"model": "gpt-live-transcribe", "languages": ["en"]},
                   "turn_detection": None}}}})
        self.timer.start()
        threading.Thread(target=self.receive, daemon=True).start()

    def send(self, event):
        with self.send_lock:
            self.socket.send(json.dumps(event, separators=(",", ":")))

    def expire(self):
        self.fail("live_session_expired")
        self.close()

    def fail(self, code):
        with self.lock:
            if self.final is None and not self.closed:
                self.error = code

    def close(self):
        with self.lock:
            self.closed = True
        self.timer.cancel()
        try:
            self.socket.close(timeout=1)
        except Exception:
            pass

    def receive(self):
        import websocket
        while not self.closed:
            try:
                raw = self.socket.recv()
                if not raw:
                    break
                event = json.loads(raw)
                kind = event.get("type")
                with self.lock:
                    if kind in {"session.updated", "transcription_session.updated"}:
                        self.ready = True
                    elif kind == "conversation.item.input_audio_transcription.delta":
                        self.partial = (self.partial + str(event.get("delta", "")))[:50000]
                    elif kind == "conversation.item.input_audio_transcription.completed":
                        self.final = str(event.get("transcript", ""))[:50000]
                        break
                    elif kind in {"error", "conversation.item.input_audio_transcription.failed"}:
                        self.error = "live_provider_error"
                        break
            except websocket.WebSocketTimeoutException:
                continue
            except Exception:
                self.fail("live_provider_disconnected")
                break
        if self.final is None and self.error is None and not self.closed:
            self.fail("live_provider_disconnected")
        self.close()

    def snapshot(self):
        with self.lock:
            return {"ok": True, "session_id": self.id, "ready": self.ready,
                    "partial": self.partial, "final": self.final, "error": self.error,
                    "committed": self.committed, "closed": self.closed}


def action(operation, body):
    global _SESSION
    if operation == "start":
        if not configured():
            raise TranscriptionError("cloud_live_not_configured", 503)
        with _LOCK:
            if _SESSION and not _SESSION.closed:
                raise TranscriptionError("cloud_live_busy", 409)
            try:
                import websocket
                ws = websocket.create_connection(URL, timeout=10,
                    header=["Authorization: Bearer " + os.environ["OPENAI_API_KEY"].strip()],
                    suppress_origin=True, redirect_limit=0)
                session = Session(ws)
                _SESSION = session
                try:
                    session.begin()
                except Exception:
                    session.close()
                    raise
            except Exception:
                raise TranscriptionError("live_provider_connection_failed", 502) from None
        return session.snapshot()
    with _LOCK:
        session = _SESSION
    sid = body.get("session_id")
    if not session or not isinstance(sid, str) or not secrets.compare_digest(session.id, sid):
        raise TranscriptionError("live_session_not_found", 404)
    if operation == "poll":
        if not session.closed and not configured():
            session.fail("cloud_live_not_configured")
            session.close()
        return session.snapshot()
    if operation == "cancel":
        session.close()
        return session.snapshot()
    if not configured():
        session.close()
        raise TranscriptionError("cloud_live_not_configured", 503)
    try:
        # Serialize client append/commit operations, preserving the audio sequence.
        with session.send_lock:
            with session.lock:
                if session.closed or not session.ready or session.committed:
                    raise TranscriptionError("live_session_not_accepting_audio", 409)
                if operation == "append":
                    raw = body.get("audio")
                    seq = body.get("sequence")
                    if (type(seq) is not int or seq != session.next_seq
                            or not isinstance(raw, str) or len(raw) > 64000):
                        raise TranscriptionError("invalid_live_chunk_sequence", 400)
                    try:
                        pcm = base64.b64decode(raw, validate=True)
                    except (ValueError, binascii.Error):
                        raise TranscriptionError("invalid_live_pcm", 400) from None
                    if (not pcm or len(pcm) % 2 or len(pcm) > MAX_CHUNK_BYTES
                            or session.count + len(pcm) > MAX_PCM_BYTES):
                        raise TranscriptionError("invalid_live_pcm", 400)
                    session.count += len(pcm)
                    session.next_seq += 1
                    event = {"type": "input_audio_buffer.append", "audio": raw}
                elif operation == "commit":
                    if session.count < 4800:
                        raise TranscriptionError("live_audio_too_short", 400)
                    session.committed = True
                    event = {"type": "input_audio_buffer.commit"}
                else:
                    raise TranscriptionError("unknown_live_operation", 404)
            session.socket.send(json.dumps(event, separators=(",", ":")))
    except TranscriptionError:
        raise
    except Exception:
        session.fail("live_provider_send_failed")
        session.close()
        raise TranscriptionError("live_provider_send_failed", 502) from None
    return session.snapshot()
