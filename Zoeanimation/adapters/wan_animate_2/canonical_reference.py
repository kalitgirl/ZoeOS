"""Resolve the pinned Zoe v5.10 source-art composite without changing identity."""
from __future__ import annotations

import json
from pathlib import Path

from .provenance import fingerprint_file

PRIMARY_MANIFEST = Path("character/source_art/zoe-v510/PRIMARY_AVATAR.json")
ARTWORK = Path("character/source_art/zoe-v510/aligned/Composite_Transparent.png")
VERSION = "5.10.00"
ARTWORK_SHA256 = "5c04070d003897dbfa4d3861f60f74eeb4f97c82c68587de34965bbccf771212"
ARTWORK_BYTES = 256933


def resolve_canonical_reference(root: Path) -> tuple[Path, dict]:
    """Require the declared primary avatar and exact pinned composite bytes.

    The composite is a static source-art reference, not the live renderer.
    A later canonical artwork revision requires an explicit pin update.
    """
    root = Path(root).resolve(strict=True)
    manifest = json.loads((root / PRIMARY_MANIFEST).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("canonical Zoe primary-avatar manifest must be an object")
    if (
        manifest.get("schema") != "zoeos.primary-avatar.v1"
        or manifest.get("identity") != "Zoe"
        or manifest.get("version") != VERSION
        or manifest.get("source_art_dir") != ARTWORK.parent.as_posix()
        or manifest.get("source_asset") != "zoeos_ui/assets/zoe-v510-primary.html"
    ):
        raise ValueError("canonical Zoe primary-avatar manifest does not match v5.10.00")
    reference = (root / ARTWORK).resolve(strict=True)
    if not reference.is_relative_to(root):
        raise ValueError("canonical artwork must stay inside the repository")
    actual = fingerprint_file(reference)
    if actual != {"sha256": ARTWORK_SHA256, "size_bytes": ARTWORK_BYTES}:
        raise ValueError("canonical Zoe artwork fingerprint mismatch; review the approved source")
    return reference, {
        "identity": "Zoe",
        "version": VERSION,
        "reference_asset": ARTWORK.as_posix(),
        "reference_fingerprint": actual,
        "primary_renderer_asset": manifest["source_asset"],
        "visual_identity_verified": False,
    }
