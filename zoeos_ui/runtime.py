from __future__ import annotations

from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from threading import RLock
from pathlib import Path

from zoeos_integration.character_continuity_store import CharacterContinuityStore

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.chat_attachment_stager import ChatAttachmentStager
from zoeos_integration.cognitive_session import normalize_chat_text


@dataclass
class RuntimeMessage:
    role: str
    content: str
    at: str
    attachments: list[dict] = field(default_factory=list)


class ZoeVisualRuntime:
    """Stateful bridge between ZoeOS cognition and the persistent avatar UI."""

    def __init__(self, avatar: AvatarActivityController | None = None, cognitive_session=None,
                 attachment_stager: ChatAttachmentStager | None = None):
        self.avatar = avatar or AvatarActivityController()
        self.cognitive_session = cognitive_session
        self.attachment_stager = attachment_stager or ChatAttachmentStager()
        self._messages: list[RuntimeMessage] = []
        # Replies can retain private file content after an upload reference ages
        # out of the visible history. Privacy therefore lasts for this session.
        self._attachment_context_used = False
        self._lock = RLock()

    def load_character_continuity(self, project_root: str | Path) -> dict:
        """Trusted-host opt-in: replay private Chronicles into the existing avatar.

        This method does not expose event history, accept model-supplied changes,
        or create a second voice/motion controller. The caller owns authorization.
        A corrupt journal raises and leaves the existing avatar unchanged.
        """
        continuity = CharacterContinuityStore(project_root).read()
        with self._lock:
            self.avatar.attach_character_continuity(continuity)
            return self.avatar.current.metadata["character_continuity"].copy()

    def character_dialogue_style(self) -> dict | None:
        """Trusted read-only style provider; no journal reads during model calls."""
        with self._lock:
            return self.avatar.character_dialogue_style()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def attach_cognitive_session(self, session):
        self.cognitive_session = session
        return session

    def has_attachment_context(self) -> bool:
        with self._lock:
            return self._attachment_context_used

    def snapshot(self) -> dict:
        with self._lock:
            snapshot = {
                "avatar": self.avatar.current.to_dict(),
                "messages": [asdict(m) for m in self._messages[-24:]],
                "timestamp": self._now(),
            }
        # A configured backend may need network probes. Do not hold the avatar
        # state lock while waiting for them.
        snapshot["cognitive"] = self.cognitive_session.health() if self.cognitive_session is not None else {
            "ok": False,
            "mode": "legacy_test_adapter",
        }
        return snapshot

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

    def chat(self, text: str, *, attachments: list[dict] | None = None,
             owner_authorized: bool = True) -> dict:
        attachments = attachments or []
        clean = normalize_chat_text(text)
        if not clean and attachments:
            clean = "Describe the attached files."
        if not clean:
            return {"ok": False, "error": "empty_message"}

        with self._lock:
            if (attachments or self._attachment_context_used) and not owner_authorized:
                return {"ok": False, "error": "owner_session_required",
                        "message": "Open ZoeOS using its owner-session launch link to access this private conversation."}
            if attachments:
                self._attachment_context_used = True
            references = [
                {key: item[key] for key in ("attachment_id", "filename", "category", "media_type", "size_bytes", "url") if key in item}
                for item in attachments
            ]
            self._messages.append(RuntimeMessage("user", clean, self._now(), references))
            history = [asdict(message) for message in self._messages[-24:]]

        if self.cognitive_session is not None:
            # Long model/video calls must not hold the avatar's state lock.
            kwargs = {"history": history}
            if attachments:
                kwargs["attachments"] = attachments
            turn = self.cognitive_session.respond(clean, **kwargs)
            with self._lock:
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
                    "attachments": references,
                    "development_adapter": False,
                }

        with self._lock:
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
