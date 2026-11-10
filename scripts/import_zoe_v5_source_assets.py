#!/usr/bin/env python3
"""Stage pinned Zoe source artwork beside v5; never replace the active avatar.

python scripts/import_zoe_v5_source_assets.py BASE.zip ATLAS.zip [--v5-package V5.zip]
Use --verify-only to audit without writing project assets.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import stat
from zipfile import ZipFile

BASE_SHA = "e4dcb6204c238d5ab2fabb79bdf193b71e153f4e21a5882ebab9f96476d8f7b4"
ATLAS_SHA = "0233f6c084b27a9b44eb6de9c6c11ff8fbde04ce9763dac23eeeae74c5b8b714"
BASE = "Zoe_Base_2D_Rig/"
ATLAS = "Zoe_Rig_Reference_Atlas_v1/"
V5_HTML = "zoeos_ui/assets/experimental/zoe-rig-v5/preview.html"
TARGET = Path(__file__).resolve().parents[1] / "character/authoring_sources/zoe-v5-compatible"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def trusted_zip(path: Path, checksum: str, prefix: str, limit: int) -> ZipFile:
    if digest(path.read_bytes()) != checksum:
        raise ValueError("source_zip_digest_mismatch")
    package = ZipFile(path)
    info = package.infolist()
    names = [member.filename for member in info]
    if not info or len(info) > 512 or len(set(names)) != len(names) or sum(i.file_size for i in info) > limit:
        package.close()
        raise ValueError("source_zip_inventory")
    for member in info:
        name = member.filename
        mode = member.external_attr >> 16
        if (not name.startswith(prefix) or name.startswith("/") or "\\" in name
                or any(segment in (".", "..") for segment in name.split("/"))
                or (mode and stat.S_IFMT(mode) == stat.S_IFLNK)):
            package.close()
            raise ValueError("source_zip_unsafe_path")
    return package


def check_base(package: ZipFile) -> dict:
    manifest = json.loads(package.read(BASE + "layer_manifest.json"))
    layers = manifest.get("layers", [])
    if manifest.get("canvas") != [700, 1000] or len(layers) != 17 or len(set(x["name"] for x in layers)) != 17:
        raise ValueError("base_layer_schema")
    for layer in layers:
        rel = layer["alignedFile"]
        if not rel.startswith("Aligned_PNG/") or digest(package.read(BASE + rel)) != layer["pngSha256"]:
            raise ValueError("base_layer_digest")
    ver = json.loads(package.read(BASE + "LAYER_EXPORT_VERIFICATION.json"))
    if ver.get("editableLayerCount") != 17:
        raise ValueError("editable_layer_count")
    for filename in ("Zoe_Base_Aligned.psd", "Zoe_Base_Aligned.ora"):
        if digest(package.read(BASE + filename)) != ver["files"][filename]["sha256"]:
            raise ValueError("authoring_file_digest")
    original = [name for name in package.namelist()
                if name.startswith(BASE + "Original_Parts/") and name.endswith(".png")]
    if len(original) != 134:
        raise ValueError("source_png_count")
    return manifest


def check_atlas(package: ZipFile) -> dict:
    manifest = json.loads(package.read(ATLAS + "RIG_LAYER_AND_ATTACHMENT_MAP.json"))
    if manifest.get("version") != "reference-atlas-1.0" or len(manifest.get("source_files", [])) != 10:
        raise ValueError("reference_atlas_schema")
    for item in manifest["source_files"]:
        if digest(package.read(ATLAS + item["file"])) != item["sha256"]:
            raise ValueError("reference_atlas_digest")
    return manifest


def check_v5_pixels(base: ZipFile, manifest: dict, preview: Path) -> list[dict]:
    """Require exact RGBA pixel equality of all 17 crops, not similar filenames."""
    from PIL import Image, ImageChops
    with ZipFile(preview) as z:
        html = z.read(V5_HTML).decode("utf-8")
    key = "const layers="
    if key not in html:
        raise ValueError("v5_sprite_manifest_missing")
    entries, _ = json.JSONDecoder().raw_decode(html.split(key, 1)[1])
    base_layers = {layer["name"]: layer for layer in manifest["layers"]}
    if len(entries) != 17 or set(item["name"] for item in entries) != set(base_layers):
        raise ValueError("v5_sprite_ids")
    matches = []
    for item in entries:
        name = item["name"]
        encoded = item["data"].split("data:image/png;base64,", 1)
        if len(encoded) != 2:
            raise ValueError("v5_sprite_encoding")
        image = Image.open(io.BytesIO(base64.b64decode(encoded[1], validate=True))).convert("RGBA")
        x, y, w, h = [item[key] for key in ("x", "y", "w", "h")]
        if min(x, y, w, h) < 0 or x+w > 700 or y+h > 1000:
            raise ValueError("v5_sprite_bounds")
        with Image.open(io.BytesIO(base.read(BASE + base_layers[name]["alignedFile"]))) as original:
            aligned = original.convert("RGBA").crop((x, y, x+w, y+h))
        if image.size != (w, h) or ImageChops.difference(image, aligned).getbbox() is not None:
            raise ValueError("v5_sprite_pixel_mismatch:" + name)
        matches.append({"name": name, "rect_xywh": [x,y,w,h], "pixel_identical": True})
    return matches


def import_sources(base_path: Path, atlas_path: Path, target: Path = TARGET,
                   v5_package: Path | None = None, verify_only: bool = False) -> dict:
    with trusted_zip(base_path, BASE_SHA, BASE, 32_000_000) as base, trusted_zip(
            atlas_path, ATLAS_SHA, ATLAS, 16_000_000) as atlas:
        manifest = check_base(base)
        guidance = check_atlas(atlas)
        matches = check_v5_pixels(base, manifest, v5_package) if v5_package else []
        result = {
            "schema": "zoeos.authoring-source-bridge.v1",
            "version": "5.00.00", "status": "source_only_verified",
            "canvas_px": [700, 1000], "aligned_layers": 17,
            "original_pngs": 134, "reference_images": 10,
            "base_zip_sha256": BASE_SHA, "atlas_zip_sha256": ATLAS_SHA,
            "v5_sprite_pixel_matches": matches,
            "verified_v5_shared_art": len(matches) == 17,
            "joint_anchor_guidance": guidance["joint_anchor_guidance"],
            "production_avatar_active": False,
            "note": "Not a Cubism MOC3 or replacement for ZoeOS painted renderer."
        }
        if verify_only:
            return result
        if target.exists():
            raise FileExistsError("Source bridge already exists; overwrite forbidden")
        target.mkdir(parents=True)
        for package, prefix, folder in ((base, BASE, "base"), (atlas, ATLAS, "atlas")):
            for info in package.infolist():
                if info.is_dir():
                    continue
                path = target / folder / info.filename[len(prefix):]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(package.read(info))
        (target / "bridge-manifest.json").write_text(json.dumps(result, indent=2) + "\n")
        return result


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("base", type=Path)
    args.add_argument("atlas", type=Path)
    args.add_argument("--v5-package", type=Path)
    args.add_argument("--verify-only", action="store_true")
    args.add_argument("--target", type=Path, default=TARGET)
    opt = args.parse_args()
    result = import_sources(opt.base, opt.atlas, opt.target, opt.v5_package, opt.verify_only)
    print(json.dumps({"version": result["version"], "status": result["status"],
                      "shared_art": result["verified_v5_shared_art"],
                      "avatar_activated": result["production_avatar_active"]}, indent=2))
