"""Fail-closed selection of a persisted local conversion profile."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

_ID = re.compile(r"[a-f0-9]{32}")
_SHA = re.compile(r"[a-f0-9]{64}")


def _valid(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def verified_checkpoint(profile: dict, profile_id: str, workdir) -> tuple[dict, Path]:
    """Resolve exactly the selected checkpoint; never substitute another voice."""
    if not isinstance(profile, dict) or profile.get("id") != profile_id or not _valid(_ID, profile_id):
        raise ValueError("invalid_voice_profile")
    authorisation = profile.get("authorisation")
    if not isinstance(authorisation, dict) or authorisation.get("attested") is not True:
        raise ValueError("voice_authorisation_required")
    selected = profile.get("selected_checkpoint")
    if selected is None:
        raise ValueError("selected_profile_has_no_trained_checkpoint")
    if not _valid(_ID, selected):
        raise ValueError("invalid_selected_checkpoint")
    checkpoints = profile.get("checkpoints")
    if not isinstance(checkpoints, list):
        raise ValueError("invalid_selected_checkpoint")
    matches = [c for c in checkpoints if isinstance(c, dict) and c.get("id") == selected]
    if len(matches) != 1:
        raise ValueError("invalid_selected_checkpoint")
    ck = matches[0]
    if not _valid(_SHA, ck.get("sha256")):
        raise ValueError("invalid_checkpoint_checksum")
    path = Path(workdir(selected)) / "checkpoint.pt"
    if not path.is_file() or path.is_symlink():
        raise ValueError("selected_checkpoint_missing")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    if h.hexdigest() != ck["sha256"]:
        raise ValueError("checkpoint_integrity_failed")
    return ck, path


def selection_status(store, workdir, doctor) -> dict:
    """Report persisted selection without treating native TTS as conversion."""
    status = {"profile_id": None, "checkpoint_id": None, "ready": False,
              "checkpoint": False, "quality_tier": "engineering",
              "human_reviewed": False, "blockers": [], "selection_state": "default"}
    try:
        profile_id = store.active_id()
        if profile_id is None:
            return status
        status.update(profile_id=profile_id, selection_state="selected")
        profile = store.load(profile_id)
        ck, _ = verified_checkpoint(profile, profile_id, workdir)
        status.update(checkpoint=True, checkpoint_id=ck["id"])
        if not doctor().get("ready"):
            raise ValueError("conversion_engine_not_ready")
        status["ready"] = True
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
        status["selection_state"] = "blocked"
        status["blockers"] = [str(exc) if isinstance(exc, ValueError) and str(exc) in {
            "invalid_voice_profile", "voice_authorisation_required",
            "selected_profile_has_no_trained_checkpoint", "invalid_selected_checkpoint",
            "invalid_checkpoint_checksum", "selected_checkpoint_missing",
            "checkpoint_integrity_failed", "conversion_engine_not_ready",
            "invalid_voice_selection", "profile_not_found"
        } else "invalid_voice_selection"]
    return status
