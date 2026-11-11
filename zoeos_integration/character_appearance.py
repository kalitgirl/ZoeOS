"""Persistent character morphology: immutable birth traits, mutable styling and lasting changes.

An avatar-world continuity model, not biological DNA or evidence of personhood.
All mutations require explicit authorised host approval before persistence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BaseMorphology:
    barefoot_height_cm: float
    natural_eye_colour: str
    natural_hair_colour: str
    facial_features: tuple[str, ...]
    body_features: tuple[str, ...]

    def __post_init__(self):
        if not 80 <= self.barefoot_height_cm <= 250:
            raise ValueError("invalid barefoot height")
        if not self.natural_eye_colour.strip() or not self.natural_hair_colour.strip():
            raise ValueError("natural pigmentation required")
        if not self.facial_features or not self.body_features:
            raise ValueError("key morphology features required")


@dataclass(frozen=True)
class PermanentMark:
    mark_id: str
    kind: str
    location: str
    description: str
    active: bool = True
    residual_scar: bool = False


@dataclass
class CharacterAppearance:
    base: BaseMorphology
    styling: dict[str, str] = field(default_factory=dict)
    marks: dict[str, PermanentMark] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)

    def set_style(self, key: str, value: str, *, authorised: bool = False):
        if not authorised:
            raise PermissionError("owner-authorised appearance change required")
        if key not in {"hair_colour", "hairstyle", "makeup", "clothing", "accessories", "eye_contacts"}:
            raise ValueError("only reversible styling is editable")
        if not value.strip() or len(value) > 200:
            raise ValueError("invalid styling value")
        self.styling[key] = value
        self.history.append({"action": "style", "key": key, "value": value})

    def add_permanent_mark(self, mark: PermanentMark, *, authorised: bool = False):
        if not authorised:
            raise PermissionError("owner-authorised body change required")
        if mark.kind not in {"tattoo", "piercing", "body_modification", "scar"}:
            raise ValueError("unsupported lasting change")
        if not mark.mark_id.strip() or mark.mark_id in self.marks:
            raise ValueError("mark ID must be unique")
        if not mark.location.strip() or not mark.description.strip():
            raise ValueError("mark details required")
        self.marks[mark.mark_id] = mark
        self.history.append({"action": "added", "mark_id": mark.mark_id})

    def remove_mark(self, mark_id: str, *, scar_remains: bool, authorised: bool = False):
        if not authorised:
            raise PermissionError("owner-authorised body change required")
        previous = self.marks[mark_id]
        if not previous.active:
            raise ValueError("mark already removed")
        self.marks[mark_id] = PermanentMark(
            previous.mark_id, previous.kind, previous.location, previous.description,
            active=False, residual_scar=scar_remains,
        )
        self.history.append({"action": "removed", "mark_id": mark_id,
                             "residual_scar": scar_remains})

    def render_spec(self) -> dict[str, Any]:
        return {
            "base": {
                "barefoot_height_cm": self.base.barefoot_height_cm,
                "natural_eye_colour": self.base.natural_eye_colour,
                "natural_hair_colour": self.base.natural_hair_colour,
                "facial_features": list(self.base.facial_features),
                "body_features": list(self.base.body_features),
            },
            "styling": dict(self.styling),
            "marks": [vars(mark).copy() for mark in self.marks.values()],
            "revision": len(self.history),
        }
