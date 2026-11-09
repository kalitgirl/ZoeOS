"""Deterministic, personality-driven motion direction for Zoe's avatar.

Produces controller-neutral cues; does not execute movements or override
screen-obstruction, accessibility, or owner controls.
"""
from __future__ import annotations

from dataclasses import dataclass

from zoeos_integration.personality import Personality


@dataclass(frozen=True)
class MotionStyle:
    posture: str
    locomotion: str
    gesture: str
    gaze: str
    tempo: float
    gesture_intensity: float


def direct_motion(
    personality: Personality,
    *,
    activity: str = "idle",
    context: str = "everyday",
) -> MotionStyle:
    if activity not in {"idle", "walk", "listen", "speak", "think"}:
        raise ValueError("unsupported activity")
    if context not in {"everyday", "playful", "struggling", "reflective"}:
        raise ValueError("unsupported context")
    traits = personality.traits
    energy = max(0.0, min(1.0, traits["playfulness"] * 0.6 + traits["impulsiveness"] * 0.4))
    tempo = round(0.75 + energy * 0.45, 3)
    gesture_intensity = round(0.2 + energy * 0.6, 3)
    posture = "relaxed-open" if traits["affection"] >= 0.6 else "composed"
    locomotion = "light-bouncy" if energy >= 0.55 else "measured"
    gesture = "expressive" if traits["playfulness"] >= 0.65 else "restrained"
    gaze = "attentive" if activity == "listen" else "curious-glance"
    if activity == "think":
        gesture, gaze = "hand-to-chin", "thoughtful-avert"
    elif activity == "speak":
        gesture = "open-hand-emphasis" if traits["kindness"] >= 0.6 else gesture
    if context == "struggling":
        posture, gesture, gaze = "tense-shift", "restless-fidget", "uneasy-glance"
        tempo = round(min(1.5, tempo + 0.12), 3)
    elif context == "reflective":
        posture, gesture, gaze = "soft-shoulders", "small-gestures", "thoughtful-avert"
        tempo = round(max(0.5, tempo - 0.15), 3)
    elif context == "playful":
        gesture, locomotion = "playful-wave", "light-bouncy"
    return MotionStyle(posture, locomotion, gesture, gaze, tempo, gesture_intensity)
