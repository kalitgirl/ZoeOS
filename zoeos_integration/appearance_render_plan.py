"""Render-neutral appearance overlay plan for Zoe's existing Live2D wardrobe.

Never fabricates missing artwork. Each visual change must have an explicitly
reviewed, loaded layer binding in the current model.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from zoeos_integration.character_appearance import CharacterAppearance


@dataclass(frozen=True)
class AppearanceBinding:
    appearance_key: str
    value: str
    model_part_id: str
    artwork_loaded: bool
    reviewed: bool


def plan_appearance_layers(
    appearance: CharacterAppearance,
    *,
    model_id: str,
    identity_id: str,
    available_parts: set[str],
    bindings: Mapping[tuple[str, str], AppearanceBinding],
) -> dict:
    if not model_id.strip() or not identity_id.strip():
        raise ValueError("model and identity IDs required")
    applied: list[str] = []
    pending: list[dict[str, str]] = []
    requested = dict(appearance.styling)
    for mark in appearance.marks.values():
        if mark.active:
            requested[f"mark:{mark.mark_id}"] = mark.description
        elif mark.residual_scar:
            requested[f"scar:{mark.mark_id}"] = mark.description
    for key, value in sorted(requested.items()):
        binding = bindings.get((key, value))
        if binding is None or not binding.reviewed or not binding.artwork_loaded:
            pending.append({"key": key, "reason": "reviewed_loaded_artwork_required"})
        elif binding.model_part_id not in available_parts:
            pending.append({"key": key, "reason": "part_missing_from_model"})
        elif binding.appearance_key != key or binding.value != value:
            raise ValueError("appearance binding mismatch")
        else:
            applied.append(binding.model_part_id)
    return {
        "schema": "zoeos.appearance-layer-plan.v1",
        "model_id": model_id,
        "identity_id": identity_id,
        "natural_features": appearance.render_spec()["base"],
        "visible_overlay_parts": applied,
        "pending_artwork": pending,
        "render_executed": False,
    }
