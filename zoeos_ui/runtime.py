from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from threading import RLock

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.chat_attachment_stager import ChatAttachmentStager
from zoeos_integration.cognitive_session import normalize_chat_text


@dataclass
class RuntimeMessage:
    role: str
    content: str
    at: str


class ZoeVisualRuntime:
    """Stateful bridge between ZoeOS cognition and the persistent avatar UI."""

    def __init__(self, avatar: AvatarActivityController | None = None, cognitive_session=None,
                 attachment_stager: ChatAttachmentStager | None = None):
        self.avatar = avatar or AvatarActivityController()
        self.cognitive_session = cognitive_session
        self.attachment_stager = attachment_stager or ChatAttachmentStager()
        self._messages: list[RuntimeMessage] = []
        self._lock = RLock()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def attach_cognitive_session(self, session):
        self.cognitive_session = session
        return session

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "avatar": self.avatar.current.to_dict(),
                "messages": [asdict(m) for m in self._messages[-24:]],
                "cognitive": self.cognitive_session.health() if self.cognitive_session is not None else {
                    "ok": False,
                    "mode": "legacy_test_adapter",
                },
                "timestamp": self._now(),
            }

    def event(self, event_type: str, **payload) -> dict:
        with self._lock:
            if str(event_type).startswith("attachment_"):
                result = self.attachment_stager.handle(str(event_type), payload)
                return {
                    **result,
                    "avatar": self.avatar.current.to_dict(),
                    "timestamp": self._now(),
                }
            state = self.avatar.on_event(event_type, **payload)
            return {"ok": True, "avatar": state.to_dict(), "timestamp": self._now()}

    def chat(self, text: str) -> dict:
        clean = normalize_chat_text(text)
        if not clean:
            return {"ok": False, "error": "empty_message"}

        with self._lock:
            self._messages.append(RuntimeMessage("user", clean, self._now()))

            if self.cognitive_session is not None:
                history = [asdict(message) for message in self._messages[-24:]]
                turn = self.cognitive_session.respond(clean, history=history)
                response = turn.message or "I’m here."
                self.avatar.on_event(turn.event or "nod", emotion=turn.emotion or "calm")
                self._messages.append(RuntimeMessage("zoe", response, self._now()))
                return {
                    "ok": bool(turn.ok),
                    "message": response,
                    "avatar": self.avatar.current.to_dict(),
                    "cognitive_provider": turn.provider,
                    "cognitive_model": turn.model,
                    "skill_id": turn.skill_id,
                    "execution_receipt": turn.execution_receipt,
                    "provider_error": turn.provider_error,
                    "metadata": turn.metadata,
                    "development_adapter": False,
                }

            # Kept only for unit/regression construction that instantiates the
            # visual runtime without the actual server-side Cognitive Session.
            response, event, emotion = self._legacy_test_reply(clean.lower())
            self.avatar.on_event(event, emotion=emotion)
            self._messages.append(RuntimeMessage("zoe", response, self._now()))
            return {
                "ok": True,
                "message": response,
                "avatar": self.avatar.current.to_dict(),
                "development_adapter": True,
            }

    @staticmethod
    def _legacy_test_reply(low: str) -> tuple[str, str, str]:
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
        return "I heard you. The visual shell is connected.", "nod", "calm"
