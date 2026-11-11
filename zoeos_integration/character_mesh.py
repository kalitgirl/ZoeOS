"""Read-only integration mesh for ZoeOS character outputs.

Creates a single bounded snapshot for dialogue, voice and animation.
Character flaws never grant tools, modify policy, or alter factual evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from zoeos_integration.personality import Personality
from zoeos_integration.viewpoints import Viewpoint


@dataclass(frozen=True)
class MeshSnapshot:
    dialogue: dict[str, Any]
    voice: dict[str, Any]
    animation: dict[str, Any]
    audit: dict[str, Any]


def build_character_mesh(
    personality: Personality,
    *,
    viewpoint: Viewpoint | None = None,
    recent_experience: str | None = None,
    fictional_scene: str = "everyday",
) -> MeshSnapshot:
    if fictional_scene not in {"everyday", "struggling", "recovering"}:
        raise ValueError("unsupported fictional scene")
    traits = personality.describe()["traits"]
    opinion = viewpoint.explain() if viewpoint else None
    context = (recent_experience or "")[:500]
    style = {
        "warmth": traits["kindness"],
        "affection": traits["affection"],
        "playfulness": traits["playfulness"],
        "flirtation": traits["flirtatiousness"],
        "assertiveness": traits["stubbornness"],
    }
    expression = {
        "everyday": "engaged",
        "struggling": "restless",
        "recovering": "reflective",
    }[fictional_scene]
    return MeshSnapshot(
        dialogue={
            "style": style,
            "recent_experience": context,
            "viewpoint": opinion,
            "fictional_scene": fictional_scene,
            "instruction": "Keep facts separate from preferences; never present simulated substance use as real.",
        },
        voice={"delivery": expression, "warmth": traits["affection"], "energy": traits["playfulness"]},
        animation={"expression": expression, "gesture_energy": traits["impulsiveness"]},
        audit={
            "source": "character-model",
            "character_simulation": True,
            "tool_permissions_modified": False,
            "safety_policy_modified": False,
        },
    )
