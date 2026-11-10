"""Versioned JSON persistence for Zoe's appearance and Chronicle event export.

Appearance updates are written atomically. Loading rejects malformed or
unexpected schema, and the immutable morphology is checked against the
previously approved base identity supplied by the host.
"""
from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile

from zoeos_integration.character_appearance import (
    BaseMorphology, CharacterAppearance, PermanentMark,
)

SCHEMA = "zoeos.character-appearance.v1"


def save_appearance(path: str | Path, appearance: CharacterAppearance) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": SCHEMA,
        "base": asdict(appearance.base),
        "styling": dict(appearance.styling),
        "marks": {key: asdict(value) for key, value in appearance.marks.items()},
        "history": list(appearance.history),
    }
    serialised = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False)
    fd, temp = tempfile.mkstemp(prefix=".zoe-appearance-", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(serialised)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, destination)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def load_appearance(path: str | Path, *, approved_base: BaseMorphology) -> CharacterAppearance:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("schema") != SCHEMA:
        raise ValueError("unsupported appearance schema")
    base = BaseMorphology(**payload["base"])
    if base != approved_base:
        raise ValueError("natural identity differs from approved base")
    styling = payload["styling"]
    if not isinstance(styling, dict) or any(
        key not in {"hair_colour", "hairstyle", "makeup", "clothing", "accessories", "eye_contacts"}
        or not isinstance(value, str) for key, value in styling.items()
    ):
        raise ValueError("invalid styling")
    marks = {key: PermanentMark(**value) for key, value in payload["marks"].items()}
    if any(key != mark.mark_id for key, mark in marks.items()):
        raise ValueError("mark IDs inconsistent")
    history = payload["history"]
    if not isinstance(history, list):
        raise ValueError("invalid appearance history")
    return CharacterAppearance(base, styling, marks, history)


def chronicles_appearance_events(appearance: CharacterAppearance) -> tuple[dict, ...]:
    """Read-only export for the Chronicles adapter; no automatic journal writes."""
    return tuple({
        "kind": "chronicles.appearance_change",
        "sequence": i + 1,
        "details": dict(change),
    } for i, change in enumerate(appearance.history))
