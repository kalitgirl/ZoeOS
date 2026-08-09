from dataclasses import dataclass, asdict, field
from time import monotonic


@dataclass
class AvatarActivity:
    """Serializable state shared by ZoeOS cognitive/runtime and visual shell.

    The first three fields intentionally preserve the v0.7 contract.  The
    remaining fields make the state useful to an animated UI without forcing
    animation decisions into the cognitive core.
    """

    state: str
    prop: str | None = None
    detail: str = ""
    emotion: str = "calm"
    gesture: str = "idle"
    anchor: str = "center"
    speaking: bool = False
    attention: str = "user"
    intensity: float = 0.35
    interruptible: bool = True
    metadata: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


class AvatarActivityController:
    """State controller for Zoe's persistent on-screen presence.

    It accepts semantic events from the rest of ZoeOS.  Rendering remains the
    UI's job, so future Live2D/Spine/3D renderers can consume this same state.
    """

    VALID_ANCHORS = {
        "center",
        "left",
        "right",
        "bottom",
        "edge_perch",
        "sidebar_lean",
        "safe_corner",
    }

    GESTURE_BY_EVENT = {
        "idle": "idle",
        "thinking": "thinking",
        "typing": "typing",
        "success": "celebrate",
        "failure": "concerned",
        "wave": "wave",
        "nod": "nod",
        "point": "point",
        "laugh": "laugh",
        "comfort": "comfort",
        "flirt": "flirty",
        "shy": "shy",
        "listen": "listen",
    }

    def __init__(self):
        self.current = AvatarActivity("idle")
        self._changed_at = monotonic()

    def _replace(self, **changes):
        data = self.current.to_dict()
        data.update(changes)
        # Keep the public payload bounded and predictable.
        data["intensity"] = max(0.0, min(1.0, float(data.get("intensity", 0.35))))
        self.current = AvatarActivity(**data)
        self._changed_at = monotonic()
        return self.current

    def set_anchor(self, anchor: str):
        if anchor not in self.VALID_ANCHORS:
            raise ValueError(f"invalid_avatar_anchor:{anchor}")
        return self._replace(anchor=anchor, state="moving", gesture="walk")

    def set_emotion(self, emotion: str, intensity: float | None = None):
        change = {"emotion": emotion}
        if intensity is not None:
            change["intensity"] = intensity
        return self._replace(**change)

    def set_gesture(self, gesture: str, detail: str = ""):
        return self._replace(state="gesture", gesture=gesture, detail=detail)

    def set_speaking(self, speaking: bool, detail: str = ""):
        return self._replace(
            state="speaking" if speaking else "idle",
            speaking=bool(speaking),
            gesture="talk" if speaking else "idle",
            detail=detail,
            attention="user",
        )

    def on_event(self, event_type, source_kind=None, active=False, **payload):
        """Translate ZoeOS semantic events into visual activity state."""
        if event_type == "tool_started" and source_kind == "web" and active:
            return self._replace(
                state="web_search",
                prop="smartphone",
                detail="live_web_tool_active",
                gesture="phone",
                attention="prop",
                emotion=payload.get("emotion", "curious"),
            )
        if event_type in ("tool_completed", "tool_failed") and source_kind == "web":
            return self._replace(
                state="idle",
                prop=None,
                detail="live_web_tool_finished",
                gesture="idle",
                attention="user",
            )
        if event_type == "speak_started":
            return self.set_speaking(True, payload.get("detail", "speech_active"))
        if event_type in ("speak_finished", "speak_cancelled"):
            return self.set_speaking(False, payload.get("detail", "speech_finished"))
        if event_type == "move":
            return self.set_anchor(payload.get("anchor", "center"))
        if event_type == "emotion":
            return self.set_emotion(payload.get("emotion", "calm"), payload.get("intensity"))
        if event_type in self.GESTURE_BY_EVENT:
            return self._replace(
                state=event_type,
                gesture=self.GESTURE_BY_EVENT[event_type],
                emotion=payload.get("emotion", self.current.emotion),
                attention=payload.get("attention", "user"),
                detail=payload.get("detail", ""),
            )
        return self.current
