#!/usr/bin/env python3
"""Verify or reconstruct original Zoe v5.10 source archives checked into GitHub.

Run: python scripts/verify_zoe_v510_artwork.py
     python scripts/verify_zoe_v510_artwork.py --extract /path/to/output
Exact source bytes are retained in SHA-256-pinned .partNNN Git blobs.
"""
from __future__ import annotations
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "character/source_art/zoe-v510/archive-manifest.json"
SOURCE = ROOT / "character/source_art/zoe-v510/aligned"
PRIMARY = ROOT / "zoeos_ui/assets/zoe-v510-primary.html"
PREVIEW = ROOT / "zoeos_ui/assets/experimental/zoe-rig-v510/preview.html"
PRIMARY_SHA = "8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86"
PREVIEW_SHA = "afcdff39202af2f6fa21c078c9cbe8bdf95998f960add25f69db0f9797f26d63"

def digest(data: bytes) -> str:
    return sha256(data).hexdigest()

def verify(extract: Path | None = None) -> dict:
    manifest = json.loads(MANIFEST.read_text())
    if manifest.get("schema") != "zoeos.v510-source-archive.v1":
        raise ValueError("Unknown original artwork archive schema")
    if len(manifest.get("archives", [])) != 3:
        raise ValueError("Three original source archives required")
    result = {}
    for archive in manifest["archives"]:
        parts = archive.get("parts", [])
        if not parts or len(parts) > 40:
            raise ValueError("Unsafe original artwork part inventory")
        chunks = []
        for part in parts:
            path = (ROOT / part["path"]).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file():
                raise ValueError("Missing or unsafe source segment " + part["path"])
            data = path.read_bytes()
            if len(data) != part["size_bytes"] or digest(data) != part["sha256"]:
                raise ValueError("Source segment checksum mismatch: " + part["path"])
            chunks.append(data)
        original = b"".join(chunks)
        name = archive["name"]
        if "/" in name or "\\" in name or ".." in name:
            raise ValueError("Unsafe source archive name")
        if len(original) != archive["size_bytes"] or digest(original) != archive["sha256"]:
            raise ValueError("Source archive digest mismatch: " + name)
        with ZipFile(BytesIO(original)) as z:
            if z.testzip() is not None:
                raise ValueError("Corrupted original archive: " + name)
            result[name] = {"size_bytes": len(original), "sha256": digest(original),
                            "members": len(z.namelist())}
            if name == "Zoe_Base_2D_Rig.zip":
                aligned = [n for n in z.namelist()
                           if n.startswith("Zoe_Base_2D_Rig/Aligned_PNG/") and n.endswith(".png")]
                if len(aligned) != 17:
                    raise ValueError("Expected exactly 17 aligned source layers")
                for n in aligned + ["Zoe_Base_2D_Rig/Composite_Transparent.png"]:
                    local = SOURCE / Path(n).name
                    if not local.is_file() or local.read_bytes() != z.read(n):
                        raise ValueError("Source PNG differs from owner archive: " + n)
        if extract:
            extract.mkdir(parents=True, exist_ok=True)
            (extract / name).write_bytes(original)
    if digest(PRIMARY.read_bytes()) != PRIMARY_SHA:
        raise ValueError("Primary avatar HTML changed without approval")
    if digest(PREVIEW.read_bytes()) != PREVIEW_SHA:
        raise ValueError("Review preview HTML changed without approval")
    if b"zoeos-primary-receiver" not in PRIMARY.read_bytes():
        raise ValueError("Primary v5.10 message receiver missing")
    return result

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", type=Path)
    args=parser.parse_args()
    print(json.dumps(verify(args.extract), indent=2))
