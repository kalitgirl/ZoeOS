"""Build identity-validated controller commands from the Zoe character mesh.

This adapter prepares data only. Actual device and audio/avatar execution
must be performed by a separately authorised host controller.
"""
from __future__ import annotations

from zoeos_integration.canonical_identity import (
    CanonicalIdentity, EmbodimentRequest, validate_embodiment,
)
from zoeos_integration.character_mesh import MeshSnapshot
from zoeos_integration.motion_personality import MotionStyle


def prepare_controller_commands(
    identity: CanonicalIdentity,
    snapshot: MeshSnapshot,
    *,
    avatar_asset_sha256: str,
    voice_asset_sha256: str,
    motion: MotionStyle | None = None,
) -> dict:
    if snapshot.audit.get("character_simulation") is not True:
        raise ValueError("trusted character mesh snapshot required")
    if snapshot.audit.get("tool_permissions_modified") is not False:
        raise ValueError("character mesh must not modify tool permissions")
    animation = snapshot.animation
    voice = snapshot.voice
    validated = validate_embodiment(identity, EmbodimentRequest(
        character_id=identity.character_id,
        avatar_asset_sha256=avatar_asset_sha256,
        voice_asset_sha256=voice_asset_sha256,
        expression=str(animation.get("expression", "neutral")),
        gesture="idle",
        delivery=str(voice.get("delivery", "natural")),
    ))
    return {
        "schema": "zoeos.embodiment-command.v1",
        "character_id": validated["character_id"],
        "avatar": {
            "asset_sha256": validated["avatar_asset_sha256"],
            "expression": validated["expression"],
            "gesture": validated["gesture"],
        },
        "motion": ({
            "posture": motion.posture,
            "locomotion": motion.locomotion,
            "gesture": motion.gesture,
            "gaze": motion.gaze,
            "tempo": motion.tempo,
            "gesture_intensity": motion.gesture_intensity,
        } if motion is not None else None),
        "voice": {
            "asset_sha256": validated["voice_asset_sha256"],
            "delivery": validated["delivery"],
        },
        "identity_finalised": validated["identity_finalised"],
        "execution_authorised": False,
    }
