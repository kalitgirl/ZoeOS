"""Reproducible cleanup of the supplied facial JPEGs; never process body art."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent
SOURCE_COMMIT = "b4644ed96ca5f5108f1d68702681625a519caf50"
# Explicit source-space exclusions of separate neighboring artwork. None moves,
# rescales or reconstructs the intended feature.
ROIS = {
    "eyelid-closed-skin-variant-a": (150, 0, 1280, 700),
    "eyelid-closed-skin-variant-b": (0, 0, 1150, 900),
    "mouth-open-tongue-extended-with-edge-content": (80, 0, 1100, 960),
    "mouth-open-tongue-extended-variant-b": (80, 0, 1200, 960),
    "mouth-parted-variant-b": (250, 250, 1200, 850),
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def matte(rgb: np.ndarray, *, keep: int = 1, roi=None, edge_band=40):
    """Estimate only the outside alpha fringe, retaining enclosed white paint.

    A JPEG flattened against white has no original alpha to recover exactly.
    The opaque interior remains byte-identical; a source-specific exterior band
    estimates alpha from the nearest interior color and removes its white matte.
    Low-alpha colors are regularized to suppress JPEG noise; the measured
    white-background reconstruction error is recorded in the report.
    """
    height, width, _ = rgb.shape
    within = np.ones((height, width), dtype=bool)
    if roi is not None:
        within[:] = False
        x0, y0, x1, y1 = roi
        within[y0:y1, x0:x1] = True
    distance_from_white = 255 - rgb.min(axis=2).astype(np.int16)
    labels, total = ndi.label((distance_from_white > 5) & within)
    sizes = np.bincount(labels.ravel())
    candidates = sorted(range(1, total + 1), key=lambda i: int(sizes[i]), reverse=True)
    chosen = [i for i in candidates[:keep] if sizes[i] >= 100]
    if len(chosen) != keep:
        raise ValueError("Expected source facial components were not found")
    selected = np.isin(labels, chosen)
    silhouette = ndi.binary_fill_holes(selected) & within
    inside = ndi.distance_transform_edt(silhouette)
    # Tiny white JPEG pinholes at the contour are background contamination,
    # whereas enclosed white paint deeper inside includes teeth and highlights.
    enclosed_white = silhouette & ~selected & (inside > 8)
    effective_band = min(float(edge_band), float(inside.max()) * .8)
    core = (inside > effective_band) | enclosed_white
    if not core.any():
        raise ValueError("No opaque facial interior")
    _, nearest = ndi.distance_transform_edt(~core, return_indices=True)
    delta = 255.0 - rgb.astype(np.float64)
    reference = rgb[nearest[0], nearest[1]].astype(np.float64)
    # Smooth the nearest-color field to avoid Voronoi streaks when neighboring
    # interior samples belong to different JPEG/chroma blocks.
    reference = ndi.gaussian_filter(reference, sigma=(6, 6, 0))
    interior_delta = 255.0 - reference
    numerator = (delta * interior_delta).sum(axis=2)
    denominator = (interior_delta * interior_delta).sum(axis=2)
    estimate = np.divide(numerator, denominator, out=np.ones_like(numerator), where=denominator > 4)
    # An alpha below this bound would require a negative foreground channel.
    lower = delta.max(axis=2) / 255.0
    alpha = np.clip(np.maximum(estimate, lower), 1 / 255, 1)
    alpha[core] = 1
    alpha[~silhouette] = 0
    alpha8 = np.rint(alpha * 255).astype(np.uint8)
    # Round upward at the feasibility bound so white reconstruction stays valid.
    alpha8[silhouette] = np.maximum(alpha8[silhouette], np.ceil(lower[silhouette] * 255).astype(np.uint8))
    alpha8[silhouette] = np.maximum(alpha8[silhouette], 1)
    af = alpha8.astype(np.float64) / 255
    foreground = np.divide(rgb.astype(np.float64) - (1 - af[..., None]) * 255,
                           af[..., None], out=np.zeros_like(delta), where=af[..., None] > 0)
    # Unmatting nearly-white JPEG samples magnifies chroma noise by 1/alpha.
    # Regularize only translucent exterior pixels toward a smooth color prior.
    # Deep opaque paint remains unchanged; edge reconstruction error is reported.
    regularization = np.clip((.8 - af) / .8, 0, 1) ** 2
    regularization[core | ~silhouette] = 0
    foreground = (1 - regularization[..., None]) * foreground + regularization[..., None] * reference
    output = np.dstack((np.rint(np.clip(foreground, 0, 255)).astype(np.uint8), alpha8))
    output[~silhouette, :3] = 0
    output[core, :3] = rgb[core]
    reconstructed = np.rint(output[..., :3] * af[..., None] + 255 * (1 - af[..., None])).astype(np.uint8)
    error = np.abs(reconstructed.astype(np.int16) - rgb.astype(np.int16))
    visible = output[..., 3] > 0
    components = ndi.label(visible)[1]
    holes = ndi.binary_fill_holes(visible) & ~visible
    assert components == keep and not holes.any()
    assert np.array_equal(output[core, :3], rgb[core])
    assert np.all(output[core, 3] == 255)
    assert error[silhouette].max(initial=0) <= 32
    return output, {
        "components": components,
        "enclosed_alpha_holes": int(holes.sum()),
        "opaque_core_pixels": int(core.sum()),
        "protected_enclosed_white_pixels": int(enclosed_white.sum()),
        "opaque_core_rgb_changed_pixels": int(np.any(output[core, :3] != rgb[core], axis=1).sum()),
        "white_recomposition_max_channel_error_inside_silhouette": int(error[silhouette].max(initial=0)),
        "white_recomposition_mean_channel_error_inside_silhouette": float(error[silhouette].mean()),
        "edge_rgb_regularized_pixels": int((regularization > 0).sum()),
        "antialiased_edge_pixels": int(((alpha8 > 0) & (alpha8 < 255)).sum()),
        "edge_matting_band_pixels": effective_band,
        "bbox": list(Image.fromarray(alpha8).getbbox()),
        "roi": list(roi) if roi is not None else None,
        "source_canvas_clipped": bool(visible[0].any() or visible[-1].any() or visible[:, 0].any() or visible[:, -1].any()),
    }


def main():
    destination = ROOT / "cleaned"
    destination.mkdir(exist_ok=True)
    cropped = ROOT / "cropped"
    cropped.mkdir(exist_ok=True)
    records = []
    for source in sorted((ROOT / "originals").glob("zoeos-facial-*.jpg")):
        key = source.stem.removeprefix("zoeos-facial-")
        keep = 2 if ("eye-open-with-brow" in key or key == "eyebrows-two-shapes-combined") else 1
        with Image.open(source) as image:
            rgb = np.asarray(image.convert("RGB"))
        band = 48 if key.startswith("iris-") else 32 if key.startswith("face-") else 40
        rgba, qa = matte(rgb, keep=keep, roi=ROIS.get(key), edge_band=band)
        output = destination / (source.stem + ".png")
        Image.fromarray(rgba).save(output)
        Image.fromarray(rgba).crop(qa["bbox"]).save(cropped / output.name)
        records.append({"id": source.stem, "source": str(source.relative_to(ROOT)),
                        "source_sha256": digest(source), "output": str(output.relative_to(ROOT)),
                        "output_sha256": digest(output), "canvas": [int(rgb.shape[1]), int(rgb.shape[0])],
                        "qa": qa, "aligned_to_model": False, "runtime_ready": False})
    report = {
        "schema_version": 1, "status": "cleaned_facial_source_layers_pending_alignment_and_keyforms",
        "source_commit": SOURCE_COMMIT, "source_images": len(records),
        "scope": "Only the existing isolated facial JPEGs. No body artwork, pose artwork or compiled model changed.",
        "method": "Programmed exterior matting with enclosed-white protection and smooth-color regularization of translucent JPEG edges. Interior RGB, canvas and feature positions are preserved; edge error is quantified.",
        "limitations": ["JPEG exterior alpha is estimated rather than an original alpha channel.",
                        "A source already clipped by its canvas remains clipped.",
                        "Closed-flat-eyelid variant A retains its connected bottom strip pending explicit contour authoring.",
                        "Variants have not been registered to a common model and do not author blink or speech keyforms."],
        "files": records,
    }
    (ROOT / "cleanup-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"images": len(records), "output": str(destination),
                      "holes": sum(r["qa"]["enclosed_alpha_holes"] for r in records),
                      "changed_core_pixels": sum(r["qa"]["opaque_core_rgb_changed_pixels"] for r in records),
                      "max_white_recomposition_error": max(r["qa"]["white_recomposition_max_channel_error_inside_silhouette"] for r in records)}))


if __name__ == "__main__":
    main()
