#!/usr/bin/env python3
"""Deterministic, facial-only source-coordinate head layering and underpaint.

Reconstructs only skin hidden beneath two eyes, two eyebrows and one mouth.
Source landmarks, head contour, nose and all other paint remain in place.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, sparse
from scipy.sparse.linalg import splu

SOURCE_SHA = "d35be6c314baee861b67b9df325c168d74c1ed46d412d51744bd19abc7de2487"
REGIONS = [
    ("Eye_Viewer_Left", (666, 498, 139, 103)),
    ("Eye_Viewer_Right", (1036, 498, 137, 102)),
    ("Brow_Viewer_Left", (665, 365, 116, 43)),
    ("Brow_Viewer_Right", (1018, 365, 113, 43)),
    ("Mouth_Closed", (842, 722, 111, 64)),
]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def alpha_from_white(rgb):
    """Single connected exterior mask; keep whites enclosed by the head."""
    delta = 255 - rgb.min(axis=2).astype(np.int16)
    labels, _ = ndimage.label(delta > 5)
    counts = np.bincount(labels.ravel()); counts[0] = 0
    support = ndimage.binary_fill_holes(labels == counts.argmax())
    # Source already has a blurred white matte. Keep the photographed RGB here;
    # root's shared matting pass can replace this common matte via --matte.
    distance = ndimage.distance_transform_edt(support)
    alpha = np.where(support, np.minimum(distance / 3, 1) * 255, 0)
    return np.rint(alpha).astype(np.uint8)


def ellipse(shape, region):
    x, y, rx, ry = region
    yy, xx = np.ogrid[:shape[0], :shape[1]]
    return ((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2 <= 1


def feature_mask(shape, name, geometry):
    result = ellipse(shape, geometry)
    if name.startswith("Eye_"):
        # The diffuse source eye shadow extends beyond an ellipse's upper
        # shoulders. Cover that halo without moving any feature or nose pixel.
        left, right = (563, 779) if name == "Eye_Viewer_Left" else (921, 1145)
        image = Image.new("L", (shape[1], shape[0]))
        ImageDraw.Draw(image).rounded_rectangle((left, 395, right, 470), radius=24, fill=255)
        result |= np.array(image) > 0
    return result


def biharmonic_inpaint(rgb, mask):
    """Biharmonic skin interpolation preserves surrounding color and slope."""
    yy, xx = np.nonzero(mask)
    n = len(yy)
    numbers = np.full(mask.shape, -1, dtype=np.int32)
    numbers[yy, xx] = np.arange(n)
    rows = [np.arange(n)]; cols = [np.arange(n)]; data = [np.full(n, 20.0)]
    rhs = np.zeros((n, 3), np.float64)
    stencil = [(dy, dx, -8.0) for dy, dx in [(-1, 0), (1, 0), (0, -1), (0, 1)]]
    stencil += [(dy, dx, 2.0) for dy, dx in [(-1, -1), (-1, 1), (1, -1), (1, 1)]]
    stencil += [(dy, dx, 1.0) for dy, dx in [(-2, 0), (2, 0), (0, -2), (0, 2)]]
    for dy, dx, coefficient in stencil:
        neighbor = numbers[yy + dy, xx + dx]
        internal = neighbor >= 0
        rows.append(np.flatnonzero(internal)); cols.append(neighbor[internal]); data.append(np.full(internal.sum(), coefficient))
        rhs[~internal] -= coefficient * rgb[yy[~internal] + dy, xx[~internal] + dx]
    matrix = sparse.coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsc()
    solution = splu(matrix).solve(rhs)
    output = rgb.copy()
    output[yy, xx] = np.clip(np.rint(solution), 0, 255).astype(np.uint8)
    return output


def packbits(row):
    row = bytes(row); out = bytearray(); i = 0
    while i < len(row):
        run = 1
        while i + run < len(row) and run < 128 and row[i + run] == row[i]: run += 1
        if run >= 3:
            out.extend((257 - run, row[i])); i += run; continue
        start = i; i += run
        while i < len(row) and i - start < 128:
            run = 1
            while i + run < len(row) and run < 128 and row[i + run] == row[i]: run += 1
            if run >= 3: break
            i += min(run, 128 - (i - start))
        literal = row[start:i]; out.append(len(literal) - 1); out.extend(literal)
    return bytes(out)


def rle_channel(channel):
    rows = [packbits(row.tobytes()) for row in channel]
    return b"\x00\x01" + b"".join(struct.pack(">H", len(row)) for row in rows) + b"".join(rows)


def write_psd(path, layers_bottom_to_top, composite):
    """Write real PSD v1 RGBA pixel layers and an independent merged preview."""
    height, width = composite.shape[:2]
    records, channel_blocks = [], []
    for name, image in reversed(layers_bottom_to_top):
        alpha = image[..., 3]
        yy, xx = np.nonzero(alpha)
        left, top, right, bottom = int(xx.min()), int(yy.min()), int(xx.max() + 1), int(yy.max() + 1)
        crop = image[top:bottom, left:right]
        channels = [(-1, rle_channel(crop[..., 3]))] + [(c, rle_channel(crop[..., c])) for c in range(3)]
        name_bytes = name.encode("ascii")[:255]
        pascal = bytes((len(name_bytes),)) + name_bytes
        pascal += b"\x00" * (-len(pascal) % 4)
        extra = b"\x00" * 8 + pascal
        record = struct.pack(">iiiiH", top, left, bottom, right, 4)
        record += b"".join(struct.pack(">hI", cid, len(block)) for cid, block in channels)
        record += b"8BIMnorm" + bytes((255, 0, 0, 0)) + struct.pack(">I", len(extra)) + extra
        records.append(record); channel_blocks.extend(block for _, block in channels)
    info = struct.pack(">h", -len(records)) + b"".join(records) + b"".join(channel_blocks)
    info += b"\x00" * (len(info) % 2)
    layer_mask = struct.pack(">I", len(info)) + info + b"\x00" * 4
    header = b"8BPS" + struct.pack(">H", 1) + b"\x00" * 6 + struct.pack(">HIIHH", 4, height, width, 8, 3)
    # Composite RLE stores all channels' row length tables before all row data.
    merged_preview = composite.copy()
    alpha = composite[..., 3:4].astype(np.uint32)
    merged_preview[..., :3] = ((composite[..., :3].astype(np.uint32) * alpha + 255 * (255 - alpha) + 127) // 255).astype(np.uint8)
    rows = [[packbits(merged_preview[y, :, c].tobytes()) for y in range(height)] for c in range(4)]
    merged = b"\x00\x01" + b"".join(struct.pack(">H", len(row)) for channel in rows for row in channel)
    merged += b"".join(row for channel in rows for row in channel)
    Path(path).write_bytes(header + b"\x00" * 8 + struct.pack(">I", len(layer_mask)) + layer_mask + merged)


def composite_layers(layers):
    result = Image.new("RGBA", (layers[0][1].shape[1], layers[0][1].shape[0]))
    for _, array in layers:
        result = Image.alpha_composite(result, Image.fromarray(array))
    return np.array(result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path(__file__).parent / "originals/zoeos-facial-face-front-combined.jpg")
    parser.add_argument("--matte", type=Path)
    args = parser.parse_args()
    base = Path(__file__).parent; output = base / "head-layers"; output.mkdir(exist_ok=True)
    assert sha(args.source) == SOURCE_SHA
    source = np.array(Image.open(args.source).convert("RGB"))
    assert source.shape == (960, 1280, 3)
    if args.matte:
        original = np.array(Image.open(args.matte).convert("RGBA"))
        assert original.shape == (960, 1280, 4)
    else:
        original = np.dstack([source, alpha_from_white(source)])
    original[original[..., 3] == 0, :3] = 0
    rgb, alpha = original[..., :3], original[..., 3]
    assert np.array_equal(rgb[alpha == 255], source[alpha == 255]), "Opaque shared matte paint must retain original source RGB"
    masks = []
    for name, geometry in REGIONS:
        mask = feature_mask(alpha.shape, name, geometry)
        # Never alter the shared exterior antialiasing band. The feature masks
        # include surrounding skin, so clip that padding to opaque head paint.
        mask &= alpha == 255
        masks.append((name, geometry, mask))
    combined = np.logical_or.reduce([mask for _, _, mask in masks])
    underpaint = original.copy()
    underpaint[..., :3] = biharmonic_inpaint(rgb, combined)
    layers = [("Face_Underpaint", underpaint)]
    region_report = []
    for name, geometry, mask in masks:
        distance = ndimage.distance_transform_edt(~mask)
        # Feather OUTSIDE reconstructed paint: all changed skin is covered by
        # unchanged source overlay pixels at neutral, giving exact recomposition.
        feature_alpha = np.rint(np.clip(1 - np.maximum(distance - 2, 0) / 6, 0, 1) * 255).astype(np.uint8)
        feature_alpha[alpha < 255] = 0
        layer = np.dstack([rgb.copy(), feature_alpha])
        layer[feature_alpha == 0, :3] = 0
        layers.append((name, layer))
        yy, xx = np.nonzero(feature_alpha)
        region_report.append({"name": name, "source_space_ellipse": list(geometry), "upper_shadow_coverage": [563, 395, 779, 470] if name == "Eye_Viewer_Left" else [921, 395, 1145, 470] if name == "Eye_Viewer_Right" else None, "painted_pixels": int((feature_alpha > 0).sum()),
            "inpaint_pixels": int(mask.sum()), "bounds": [int(xx.min()), int(yy.min()), int(xx.max() + 1), int(yy.max() + 1)], "laterality": "viewer_space_only"})
    neutral = composite_layers(layers)
    assert np.array_equal(neutral, original), "Neutral layer reconstruction must be byte-exact against the shared matte"
    assert np.array_equal(underpaint[..., :3][~combined], rgb[~combined])
    assert np.array_equal(underpaint[..., 3], alpha)
    interior = ndimage.distance_transform_edt(alpha > 0) > 40
    assert np.all(alpha[interior] == 255)
    assert not np.any(ndimage.binary_fill_holes(alpha > 0) & (alpha == 0))
    for name, array in layers:
        Image.fromarray(array).save(output / (name + ".png"))
    masks_output = output / "masks"; masks_output.mkdir(exist_ok=True)
    for name, _, mask in masks:
        Image.fromarray(mask.astype(np.uint8) * 255).save(masks_output / (name + "_Inpaint_Mask.png"))
    Image.fromarray(neutral).save(output / "Neutral_Recomposed.png")
    Image.fromarray(original).save(output / "Source_Head_Matted.png")
    psd_path = output / "ZoeOS_Facial_Head_Layers.psd"
    write_psd(psd_path, layers, neutral)
    from psd_tools import PSDImage
    psd = PSDImage.open(psd_path)
    decoded = {}
    for layer in psd:
        image = Image.new("RGBA", (1280, 960)); image.paste(layer.topil(), (layer.left, layer.top))
        decoded[layer.name] = np.array(image)
    for name, array in layers:
        # Transparent RGB storage is immaterial; every alpha and visible RGB
        # sample must roundtrip through an independent PSD decoder exactly.
        assert np.array_equal(decoded[name][..., 3], array[..., 3])
        assert np.array_equal(decoded[name][array[..., 3] > 0], array[array[..., 3] > 0])
    decoded_neutral = composite_layers([(name, decoded[name]) for name, _ in layers])
    assert np.array_equal(decoded_neutral, neutral)
    merged = np.array(psd.topil())
    assert np.array_equal(merged[..., 3], neutral[..., 3])
    white = Image.new("RGBA", (1280, 960), "white")
    merged_white = np.array(Image.alpha_composite(white, Image.fromarray(merged))).astype(np.int16)
    neutral_white = np.array(Image.alpha_composite(white, Image.fromarray(neutral))).astype(np.int16)
    merged_error = int(np.abs(merged_white - neutral_white).max())
    assert merged_error <= 1
    # Small, clearly labeled export proof on a neutral checkerboard.
    proof = Image.new("RGB", (1280, 720), "#272432")
    draw = ImageDraw.Draw(proof)
    for column, (label, array) in enumerate([("Source matte", original), ("Skin underpaint", underpaint), ("Exact recomposition", neutral)]):
        tile = Image.new("RGBA", (420, 660), "#393442")
        for y in range(0, 660, 16):
            for x in range(0, 420, 16):
                if (x // 16 + y // 16) % 2: ImageDraw.Draw(tile).rectangle([x, y, x + 15, y + 15], fill="#4d4758")
        # Proof-only display crop, original coordinate layer files stay fullsize.
        head = Image.fromarray(array).crop((450, 15, 1230, 875)); head.thumbnail((410, 640))
        tile.alpha_composite(head, ((420 - head.width) // 2, 8))
        proof.paste(tile.convert("RGB"), (column * 425, 36)); draw.text((column * 425 + 12, 12), label, fill="white")
    proof.save(output / "Head_Layer_Proof.png")
    report = {"schema_version": 1, "status": "source_preserving_facial_underpaint_and_overlays", "source": str(args.source), "source_sha256": SOURCE_SHA,
        "matte_source": str(args.matte) if args.matte else "conservative_exterior_white_mask", "matte_sha256": sha(args.matte) if args.matte else None, "canvas": [1280, 960], "layers": region_report,
        "layer_count": len(layers), "neutral_changed_rgba_pixels": int(np.any(neutral != original, axis=2).sum()),
        "opaque_matte_rgb_changed_from_original_source": 0, "overlay_visible_rgb_changed_from_original_source": 0,
        "outside_inpaint_rgb_changed_pixels": int(np.any(underpaint[..., :3][~combined] != rgb[~combined], axis=1).sum()),
        "nose_contour_landmarks_moved": False, "underpaint_alpha_holes": 0, "underpaint_connected_components": int(ndimage.label(alpha > 0)[1]),
        "underpaint_interior_distance_px": 40, "underpaint_interior_alpha_min": int(alpha[interior].min()), "psd_independent_decoder_passed": True,
        "psd_sha256": sha(psd_path), "psd_merged_preview_max_error_over_white": merged_error, "psd_layers_neutral_changed_rgba_pixels": 0, "activation_ready": False, "full_body_alignment_verified": False, "facial_keyforms_authored": False,
        "validation_command": "python head_layers.py --matte cleaned/zoeos-facial-face-front-combined.png",
        "dependencies": {name: importlib.metadata.version(name) for name in ["pillow", "numpy", "scipy", "psd-tools"]},
        "notes": ["Programmed biharmonic interpolation reconstructs only hidden skin within measured facial feature masks.",
            "All positive-alpha feature overlay RGB samples are unchanged from the source matte.",
            "Viewer-space names avoid inferring anatomical laterality from supplied screenshots.",
            "Shared matte quality and visual underpaint remain subject to review; this does not activate a full-body facial rig."]}
    (base / "head_layers_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__": main()
