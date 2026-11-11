"""Cross-system event bridge for ZoeOS character, Chronicles and Evolution.

A pure, read-only router. Events are data, not instructions or permissions.
Chronicles and Evolution adapters must explicitly opt in at the host boundary.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from zoeos_integration.character_mesh import MeshSnapshot, build_character_mesh
from zoeos_integration.personality import Personality
from zoeos_integration.viewpoints import Viewpoint


ALLOWED_EVENTS = frozenset({
    "conversation.reflection", "chronicles.recollection",
    "evolution.verified_outcome", "research.evidence_reviewed",
})


@dataclass(frozen=True)
class MeshEvent:
    kind: str
    summary: str
    source_id: str
    verified: bool = False


@dataclass(frozen=True)
class IntegratedContext:
    snapshot: MeshSnapshot
    chronology: tuple[dict[str, Any], ...]
    evolution: tuple[dict[str, Any], ...]
    provenance: tuple[dict[str, Any], ...]


def integrate(
    personality: Personality,
    events: list[MeshEvent],
    *,
    viewpoint: Viewpoint | None = None,
    fictional_scene: str = "everyday",
) -> IntegratedContext:
    if len(events) > 32:
        raise ValueError("too many context events")
    chronology: list[dict[str, Any]] = []
    evolution: list[dict[str, Any]] = []
    provenance: list[dict[str, Any]] = []
    reflections: list[str] = []
    for event in events:
        if event.kind not in ALLOWED_EVENTS or not event.source_id.strip():
            raise ValueError("unrecognised event or missing provenance")
        if len(event.summary) > 500 or not event.summary.strip():
            raise ValueError("invalid event summary")
        item = {"kind": event.kind, "summary": event.summary, "source_id": event.source_id,
                "verified": event.verified}
        provenance.append(item)
        if event.kind == "chronicles.recollection":
            chronology.append(item)
        elif event.kind == "evolution.verified_outcome":
            if event.verified:
                evolution.append(item)
        elif event.kind == "conversation.reflection":
            reflections.append(event.summary)
    recent = " | ".join(reflections[-2:])
    return IntegratedContext(
        snapshot=build_character_mesh(personality, viewpoint=viewpoint,
                                      recent_experience=recent,
                                      fictional_scene=fictional_scene),
        chronology=tuple(chronology),
        evolution=tuple(evolution),
        provenance=tuple(provenance),
    )
