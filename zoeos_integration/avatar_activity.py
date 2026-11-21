from dataclasses import dataclass, asdict, field
from time import monotonic

from .character_continuity import CharacterContinuity


@dataclass
class AvatarActivity:
    """Serializable state shared by ZoeOS cognitive/runtime and visual shell.

    The first three fields preserve the v0.7 contract. The remaining fields
    make the state useful to an animated UI without forcing renderer details
    into the cognitive core.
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
    """Semantic state controller for Zoe's persistent on-screen presence."""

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
        "celebrate": "celebrate",
        "failure": "concerned",
        "concerned": "concerned",
        "wave": "wave",
        "nod": "nod",
        "point": "point",
        "laugh": "laugh",
        "comfort": "comfort",
        "flirt": "flirty",
        "flirty": "flirty",
        "shy": "shy",
        "listen": "listen",
        "stretch": "stretch",
        "hair_play": "hair_play",
        "hair_tuck": "hair_play",
        "sleeve_adjust": "sleeve_adjust",
        "sweater_hem_adjust": "sleeve_adjust",
        "hat_straighten": "hat_straighten",
        "pendant_touch": "pendant_touch",
        "nail_check": "nail_check",
        "weight_shift": "weight_shift",
        "leg_cross_uncross": "weight_shift",
        "boot_swing": "boot_tap",
        "boot_tap": "boot_tap",
        "arms_fold_unfold": "arms_fold_unfold",
        "small_sigh": "small_sigh",
        "look_around": "look_around",
        "lean_inspect": "listen",
        "private_smile": "private_smile",
        "chin_on_hand": "thinking",
    }

    def __init__(self, character_continuity: CharacterContinuity | None = None):
        self.current = AvatarActivity("idle")
        self._changed_at = monotonic()
        self._character_continuity = None
        self._character_context = {
            "energy": 0.5, "stress": 0.0, "reduced_motion": False,
        }
        if character_continuity is not None:
            self.attach_character_continuity(character_continuity)

    def attach_character_continuity(self, continuity: CharacterContinuity):
        """Opt in; keep the same avatar and gesture/voice controller."""
        if not isinstance(continuity, CharacterContinuity):
            raise TypeError("character_continuity_invalid")
        self._character_continuity = continuity
        return self.set_character_context()

    def character_dialogue_style(self) -> dict | None:
        """Read tone preferences from the attached character, never UI metadata.

        Each call derives a new snapshot. Private Chronicles, appearance and
        evidence text are deliberately outside this dialogue contract.
        """
        if self._character_continuity is None:
            return None
        hints = self._character_continuity.semantic_motion_hints()
        return {
            "identity_id": hints["identity_id"],
            "speech_tone_hints": dict(hints["speech_tone_hints"]),
        }

    def set_character_context(
        self, *, energy: float = 0.5, stress: float = 0.0,
        reduced_motion: bool = False,
    ):
        """Refresh renderer-neutral character hints from verified current state."""
        self._character_context = {
            "energy": energy, "stress": stress,
            "reduced_motion": reduced_motion,
        }
        self._sync_character_hints()
        return self.current

    def _sync_character_hints(self):
        if self._character_continuity is not None:
            hints = self._character_continuity.semantic_motion_hints(
                **self._character_context,
            )
            self.current.metadata = {
                **self.current.metadata,
                "character_continuity": hints,
            }

    def _replace(self, **changes):
        data = self.current.to_dict()
        data.update(changes)
        data["intensity"] = max(0.0, min(1.0, float(data.get("intensity", 0.35))))
        self.current = AvatarActivity(**data)
        self._sync_character_hints()
        self._changed_at = monotonic()
        return self.current

    def capabilities(self):
        return {
            "anchors": sorted(self.VALID_ANCHORS),
            "events": sorted(self.GESTURE_BY_EVENT),
            "gestures": sorted(set(self.GESTURE_BY_EVENT.values()) | {"walk", "talk", "phone", "heart"}),
            "semantic_state": [
                "emotion",
                "attention",
                "intensity",
                "speaking",
                "interruptible",
                "anchor",
                "gesture",
            ],
        }

    def set_anchor(self, anchor: str):
        if anchor not in self.VALID_ANCHORS:
            raise ValueError(f"invalid_avatar_anchor:{anchor}")
        return self._replace(anchor=anchor, state="moving", gesture="walk")

    def set_emotion(self, emotion: str, intensity: float | None = None):
        changes = {"emotion": emotion}
        if intensity is not None:
            changes["intensity"] = intensity
        return self._replace(**changes)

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
