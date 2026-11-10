#!/usr/bin/env python3
"""Safely stage Zoe's v5.10.00 pose difference diagnostic (not a runtime avatar).

Use: python scripts/import_zoe_rig_v510.py /path/to/Zoe_Rig_v5.10.00_Pose_Difference_Heatmap.zip
Add --verify-only for a non-writing verification.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, BadZipFile

VERSION = "5.10.00"
ZIP_HASH = "ecf98e9be629eb5ab0cbbc475a5028ffb2f8cc866c72a3980106fdc5d734da5a"
ROOT = "Zoe_Rig_v5.10.00_Pose_Difference_Heatmap/"
HTML = ROOT + "Zoe_Pose_Timeline_Rig_Preview.html"
README = ROOT + "README.md"
SOURCE = ROOT + "source_v3.70.00.zip"
ORIGINAL_HTML_HASH = "6fda26d78906d0705f4b6ea08d640cf65753a82200f736785f3d323e6b6777e5"
FIXED_HTML_HASH = "5b84022ec18e650458a48e17b70fa23c3b2e9b587e4c414eae471535e86e7e1f"
STAGED_HTML_HASH = "afcdff39202af2f6fa21c078c9cbe8bdf95998f960add25f69db0f9797f26d63"
SOURCE_HASH = "0674cf08e6adb32ee4509c18f1b66952af2409467c2b47b9f5115099284100b8"
SPRITE_FINGERPRINT = "cebbaebc3d3cb000884132bf0b58caa11c9b7a9621ef702fffa023217c4247b0"
FIX_FROM = b"Number(angles[key]||0)"
FIX_TO = b"Number(vals[key]||0)"
LAYOUT_FROM = b"main{display:flex;gap:16px;padding:16px;flex-wrap:wrap}"
LAYOUT_TO = b"main{display:flex;gap:16px;padding:16px;flex-wrap:wrap;align-items:flex-start}"
TARGET = Path(__file__).resolve().parents[1] / "zoeos_ui/assets/experimental/zoe-rig-v510"

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def verify(archive: Path) -> tuple[bytes, dict]:
    data = Path(archive).read_bytes()
    if sha(data) != ZIP_HASH:
        raise ValueError("v510_archive_checksum_mismatch")
    try:
        with ZipFile(archive) as z:
            if len(z.infolist()) != 3 or set(z.namelist()) != {HTML, README, SOURCE}:
                raise ValueError("v510_inventory_mismatch")
            if sum(i.file_size for i in z.infolist()) > 3_000_000:
                raise ValueError("v510_size_limit")
            preview = z.read(HTML)
            if sha(z.read(SOURCE)) != SOURCE_HASH:
                raise ValueError("v510_predecessor_hash")
    except BadZipFile as exc:
        raise ValueError("v510_invalid_archive") from exc
    if sha(preview) != ORIGINAL_HTML_HASH or preview.count(FIX_FROM) != 1:
        raise ValueError("v510_original_preview_hash")
    if b"runV510Comparison" not in preview or b'id="v510Heatmap"' not in preview:
        raise ValueError("v510_diagnostic_controls_missing")
    html = preview.decode("utf-8")
    marker = "const layers="
    if marker not in html:
        raise ValueError("v510_layer_manifest_missing")
    layers, _ = json.JSONDecoder().raw_decode(html.split(marker, 1)[1])
    if not isinstance(layers, list) or len(layers) != 17:
        raise ValueError("v510_layer_count")
    seen = set()
    records = []
    for item in layers:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or item["name"] in seen:
            raise ValueError("v510_layer_id")
        seen.add(item["name"])
        encoded = item.get("data", "")
        if not encoded.startswith("data:image/png;base64,"):
            raise ValueError("v510_layer_data")
        png = base64.b64decode(encoded.partition(",")[2], validate=True)
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("v510_layer_png")
        records.append(f'{item["name"]}|{sha(png)}')
    if sha("\n".join(sorted(records)).encode()) != SPRITE_FINGERPRINT:
        raise ValueError("v510_artwork_fingerprint_mismatch")
    fixed = preview.replace(FIX_FROM, FIX_TO)
    if sha(fixed) != FIXED_HTML_HASH:
        raise ValueError("v510_patch_hash_mismatch")
    # Original flex row stretched the 700x1000 stage to the entire long
    # settings-panel height (>14,000px in the tested Chromium viewport).
    # Correct only this exact, provenance-pinned CSS declaration.
    if fixed.count(LAYOUT_FROM) != 1:
        raise ValueError("v510_review_layout_unknown")
    fixed = fixed.replace(LAYOUT_FROM, LAYOUT_TO)
    if sha(fixed) != STAGED_HTML_HASH:
        raise ValueError("v510_staged_html_hash_mismatch")
    manifest = {
        "version": VERSION,
        "status": "experimental_diagnostic_only",
        "active_avatar": False,
        "cubism_runtime_model": False,
        "source_zip_sha256": ZIP_HASH,
        "original_html_sha256": ORIGINAL_HTML_HASH,
        "repaired_js_html_sha256": FIXED_HTML_HASH,
        "staged_html_sha256": STAGED_HTML_HASH,
        "preview_layout": "700x1000_aspect_preserved_no_flex_cross_axis_stretch",
        "same_17_sprites_as_v500": True,
        "sprite_fingerprint": SPRITE_FINGERPRINT,
        "features": ["neutral_vs_stride_difference_heatmap", "png_export", "decoded_sprite_report"],
        "limitations": [
            "Pixel differences are not proof of anatomical joint coverage or natural walking",
            "Requires local review; no ZoeOS primary avatar activation",
            "Standalone HTML is not a Cubism moc3/model3 export"
        ],
    }
    return fixed, manifest

def install(archive: Path, target: Path = TARGET, verify_only: bool = False) -> dict:
    preview, manifest = verify(archive)
    if verify_only:
        return manifest
    if target.exists():
        raise FileExistsError("v510_target_exists_reinstall_requires_explicit_removal")
    target.mkdir(parents=True)
    (target / "preview.html").write_bytes(preview)
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(install(args.archive, verify_only=args.verify_only), indent=2))
