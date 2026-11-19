"""Pre-import compatibility gate for external Zoe rig packages.

This validates an inventory supplied by a trusted importer. It does not
claim to inspect or install an unavailable ZIP, or replace the active avatar.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RigInventory:
    version: str
    model_id: str
    identity_id: str
    part_ids: tuple[str, ...]
    motion_ids: tuple[str, ...]
    files_verified: bool = False


REQUIRED_PARTS = frozenset({
    "Face_Base", "Body_Torso", "Body_Pelvis",
    "Arm_Left_Upper", "Arm_Right_Upper",
    "Leg_Left_Thigh", "Leg_Right_Thigh",
    "Leg_Left_Foot", "Leg_Right_Foot",
})


def assess_rig_import(inventory: RigInventory, *, expected_identity_id: str) -> dict:
    if not expected_identity_id.strip():
        raise ValueError("expected identity required")
    if not inventory.version.strip() or not inventory.model_id.strip():
        raise ValueError("rig version and model required")
    if len(inventory.part_ids) != len(set(inventory.part_ids)):
        raise ValueError("duplicate rig part IDs")
    if len(inventory.motion_ids) != len(set(inventory.motion_ids)):
        raise ValueError("duplicate rig motion IDs")
    missing = sorted(REQUIRED_PARTS - set(inventory.part_ids))
    identity_matches = inventory.identity_id == expected_identity_id
    return {
        "schema": "zoeos.rig-import-assessment.v1",
        "rig_version": inventory.version,
        "identity_matches": identity_matches,
        "missing_required_parts": missing,
        "motion_count": len(inventory.motion_ids),
        "artwork_verified": inventory.files_verified,
        "eligible_for_staged_import": bool(
            identity_matches and not missing and inventory.files_verified
        ),
        "active_avatar_replaced": False,
        "merge_performed": False,
    }
