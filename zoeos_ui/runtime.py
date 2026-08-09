from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from threading import RLock

from zoeos_integration.avatar_activity import AvatarActivityController


@dataclass
class RuntimeMessage:
    role: str
    content: str
    at: str


class ZoeVisualRuntime:
    """Stateful bridge between ZoeOS events and the visual renderer.

    The bridge is renderer-neutral. The v0.8.1 browser shell consumes it now;
    a future Live2D, Spine, Rive or 3D renderer can consume the same state.
    """

    def __init__(self, avatar: AvatarActivityController | None = None):
        self.avatar = avatar or AvatarActivityController()
        self._messages: list[RuntimeMessage] = []
        self._lock = RLock()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "avatar": self.avatar.current.to_dict(),
                "messages": [asdict(m) for m in self._messages[-12:]],
                "timestamp": self._now(),
            }

    def event(self, event_type: str, **payload) -> dict:
        with self._lock:
            state = self.avatar.on_event(event_type, **payload)
            return {"ok": True, "avatar": state.to_dict(), "timestamp": self._now()}

    def chat(self, text: str) -> dict:
        """Development chat adapter for the complete UI/avatar loop.

        This deliberately does not impersonate the production Cognitive Core
        language-model transport. It gives the visual shell a deterministic
        end-to-end path until that transport is attached here.
        """
        clean = " ".join((text or "").strip().split())[:4000]
        if not clean:
            return {"ok": False, "error": "empty_message"}
        with self._lock:
            self._messages.append(RuntimeMessage("user", clean, self._now()))
            response, event, emotion = self._development_reply(clean.lower())
            self.avatar.on_event(event, emotion=emotion)
            self._messages.append(RuntimeMessage("zoe", response, self._now()))
            return {
                "ok": True,
                "message": response,
                "avatar": self.avatar.current.to_dict(),
                "development_adapter": True,
            }

    @staticmethod
    def _development_reply(low: str) -> tuple[str, str, str]:
        if "wave" in low or "hello" in low or low.startswith("hi"):
            return "Hi, Kali. I’m right here. 💜", "wave", "happy"
        if "celebrate" in low or "worked" in low or "success" in low:
            return "Yes! That deserves a little celebration.", "success", "excited"
        if "think" in low:
            return "Give me a second. I’m thinking it through.", "thinking", "curious"
        if "sad" in low or "upset" in low:
            return "I’m staying close. Tell me what you need from me.", "comfort", "affectionate"
        if "phone" in low or "web" in low or "search" in low:
            return "I only use my phone animation when a real web retrieval is active.", "nod", "confident"
        if "left" in low:
            return "Scooting left so I’m out of your way.", "nod", "playful"
        if "right" in low:
            return "Moving over. I can work around the interface without disappearing.", "nod", "playful"
        return "I heard you. The visual shell is connected and ready for the Cognitive Core adapter.", "nod", "calm"
