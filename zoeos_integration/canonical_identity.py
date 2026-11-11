"""Canonical Zoe identity gate for future avatar and voice controllers.

This is a host-side configuration contract, not a claim of AI personhood.
Only a separately authorised owner workflow may finalise or replace identity.
"""
from __future__ import annotations

from dataclasses import dataclass
import re


_SHA = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class CanonicalIdentity:
    character_id: str
    avatar_asset_sha256: str
    voice_asset_sha256: str
    finalised: bool = False

    def __post_init__(self) -> None:
        if not self.character_id.strip():
            raise ValueError("character ID required")
        if not _SHA.fullmatch(self.avatar_asset_sha256):
            raise ValueError("avatar digest must be SHA-256")
        if not _SHA.fullmatch(self.voice_asset_sha256):
            raise ValueError("voice digest must be SHA-256")


@dataclass(frozen=True)
class EmbodimentRequest:
    character_id: str
    avatar_asset_sha256: str
    voice_asset_sha256: str
    expression: str = "neutral"
    gesture: str = "idle"
    delivery: str = "natural"


def validate_embodiment(identity: CanonicalIdentity, request: EmbodimentRequest) -> dict:
    if request.character_id != identity.character_id:
        raise ValueError("character identity mismatch")
    if identity.finalised and (
        request.avatar_asset_sha256 != identity.avatar_asset_sha256
        or request.voice_asset_sha256 != identity.voice_asset_sha256
    ):
        raise ValueError("finalised avatar or voice identity cannot be replaced by character state")
    # Before finalisation, preview assets may vary; after finalisation only
    # expression, gesture and delivery are runtime-adjustable.
    for value in (request.expression, request.gesture, request.delivery):
        if not value or len(value) > 80:
            raise ValueError("invalid runtime presentation parameter")
    return {
        "character_id": identity.character_id,
        "avatar_asset_sha256": request.avatar_asset_sha256,
        "voice_asset_sha256": request.voice_asset_sha256,
        "expression": request.expression,
        "gesture": request.gesture,
        "delivery": request.delivery,
        "identity_finalised": identity.finalised,
        "controller_execution": False,
    }
