"""Read-only local asset registry; no model loading or downloads."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import hmac
import re

KINDS = frozenset({"character", "rig", "image", "audio"})

@dataclass(frozen=True)
class Asset:
    id: str
    kind: str
    relative_path: str
    sha256: str
    character_id: str | None = None

class AssetRegistry:
    def __init__(self, root: Path, assets: list[Asset]):
        self.root = Path(root).resolve(strict=True)
        self.assets = {}
        for asset in assets:
            if not asset.id or asset.id in self.assets or asset.kind not in KINDS:
                raise ValueError("Invalid or duplicate asset")
            if not re.fullmatch(r"[0-9a-f]{64}", asset.sha256):
                raise ValueError("Invalid SHA-256 digest")
            self.assets[asset.id] = asset

    def list(self, kind: str) -> tuple[Asset, ...]:
        if kind not in KINDS:
            raise ValueError("Unknown asset kind")
        return tuple(a for a in self.assets.values() if a.kind == kind)

    def verify(self, asset_id: str, kind: str, character_id: str | None = None) -> Path:
        asset = self.assets[asset_id]
        if asset.kind != kind:
            raise ValueError("Asset kind mismatch")
        if character_id is not None and asset.character_id != character_id:
            raise ValueError("Character identity mismatch")
        relative = Path(asset.relative_path)
        if relative.is_absolute():
            raise ValueError("Absolute asset path prohibited")
        path = (self.root / relative).resolve(strict=True)
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ValueError("Asset outside registry or not a file")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if not hmac.compare_digest(digest, asset.sha256):
            raise ValueError("Asset content changed")
        return path
