"""Explicit, versioned asset manifest loader. No automatic discovery."""
import json
from pathlib import Path
from .assets import Asset, AssetRegistry

def load_manifest(root: Path, manifest: Path) -> AssetRegistry:
    with Path(manifest).open("rb") as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("Asset manifest exceeds size limit")
    data = json.loads(raw)
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Unsupported manifest version")
    rows = data.get("assets")
    if not isinstance(rows, list):
        raise ValueError("Expected asset list")
    assets = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid asset entry")
        for field in ("id", "kind", "relative_path", "sha256"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError("Invalid asset field: " + field)
        character = row.get("character_id")
        if character is not None and (not isinstance(character, str) or not character.strip()):
            raise ValueError("Invalid character identifier")
        assets.append(Asset(**row))
    registry = AssetRegistry(root, assets)
    characters = {a.id for a in registry.list("character")}
    for asset in assets:
        if asset.kind == "rig" and asset.character_id is None:
            raise ValueError("Rig must identify its character")
        if asset.character_id is not None and asset.character_id not in characters:
            raise ValueError("Unknown character association")
    return registry

def verify_character_rig(registry: AssetRegistry, character_id: str, rig_id: str):
    character = registry.verify(character_id, "character")
    rig = registry.verify(rig_id, "rig", character_id)
    return character, rig
