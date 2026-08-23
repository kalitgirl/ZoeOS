"""Local precision editing primitives for Zoe ImageGen v0.7.

The editor keeps image manipulation deterministic and offline. White mask
pixels are regenerated and black pixels are preserved. v0.7 adds explicit
feather/dilate controls plus transparent repair and object-removal presets.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class PrecisionEditError(ValueError):
    """Raised when an edit request cannot be executed precisely and locally."""


EDIT_PRESETS = {"precise", "repair", "object_remove"}
_PRESET_DEFAULTS = {
    "precise": {"feather": 0.0, "dilate": 0, "prompt_suffix": ""},
    "repair": {
        "feather": 2.0,
        "dilate": 2,
        "prompt_suffix": "Repair only the masked defect and preserve the surrounding image faithfully.",
    },
    "object_remove": {
        "feather": 4.0,
        "dilate": 8,
        "prompt_suffix": "Remove the masked object and reconstruct the surrounding background naturally without adding a replacement object.",
    },
}


def local_image_file(source: str, label: str = "image") -> str:
    raw = str(source or "").strip()
    if not raw:
        raise PrecisionEditError(f"{label} path must not be empty")
    if "://" in raw:
        raise PrecisionEditError(f"{label} must be a local file for offline Precision Editor")
    path = Path(raw).expanduser().resolve()
    if not path.exists():
        raise PrecisionEditError(f"{label} file does not exist: {path}")
    if not path.is_file():
        raise PrecisionEditError(f"{label} must be a file: {path}")
    return str(path)


def resolve_edit_controls(
    preset: str = "precise",
    feather_radius: float = 0.0,
    dilate_radius: int = 0,
) -> dict[str, Any]:
    preset = str(preset or "precise").strip().lower()
    if preset not in EDIT_PRESETS:
        raise PrecisionEditError(f"unsupported edit preset: {preset}")
    requested_feather = float(feather_radius)
    requested_dilate = int(dilate_radius)
    if not 0.0 <= requested_feather <= 64.0:
        raise PrecisionEditError("mask feather radius must be between 0 and 64 pixels")
    if not 0 <= requested_dilate <= 64:
        raise PrecisionEditError("mask dilate radius must be between 0 and 64 pixels")
    defaults = _PRESET_DEFAULTS[preset]
    return {
        "preset": preset,
        "requested": {"feather_radius": requested_feather, "dilate_radius": requested_dilate},
        "effective": {
            "feather_radius": max(requested_feather, float(defaults["feather"])),
            "dilate_radius": max(requested_dilate, int(defaults["dilate"])),
        },
        "prompt_suffix": str(defaults["prompt_suffix"]),
    }


def apply_edit_prompt(prompt: str, controls: dict[str, Any]) -> str:
    base = str(prompt or "").strip()
    if not base:
        raise PrecisionEditError("edit prompt must not be empty")
    suffix = str(controls.get("prompt_suffix") or "").strip()
    return f"{base} {suffix}".strip() if suffix else base


def process_mask(mask: Any, *, feather_radius: float = 0.0, dilate_radius: int = 0):
    """Return a transformed L-mode mask using local Pillow operations only."""
    from PIL import ImageFilter  # type: ignore

    transformed = mask.convert("L")
    dilate = int(dilate_radius)
    feather = float(feather_radius)
    if dilate:
        transformed = transformed.filter(ImageFilter.MaxFilter(dilate * 2 + 1))
    if feather:
        transformed = transformed.filter(ImageFilter.GaussianBlur(radius=feather))
    return transformed


def build_precision_edit_plan(
    *,
    mode: str,
    source_image: str,
    mask_image: str | None = None,
    target_width: int = 1024,
    target_height: int = 1024,
    preset: str = "precise",
    feather_radius: float = 0.0,
    dilate_radius: int = 0,
) -> dict[str, Any]:
    mode = str(mode).strip().lower()
    if mode not in {"inpaint", "outpaint"}:
        raise PrecisionEditError("Precision Editor v0.7 supports inpaint and outpaint")
    source = local_image_file(source_image, "source image")
    mask = None
    if mode == "inpaint":
        if not mask_image:
            raise PrecisionEditError("inpaint requires a mask image")
        mask = local_image_file(mask_image, "mask image")
    elif mask_image:
        raise PrecisionEditError("outpaint builds its mask automatically; mask_image must be omitted")

    width, height = int(target_width), int(target_height)
    if not 256 <= width <= 4096 or not 256 <= height <= 4096:
        raise PrecisionEditError("target width and height must be between 256 and 4096")
    controls = resolve_edit_controls(preset, feather_radius, dilate_radius)

    payload = {
        "schema": "zoeos.imagegen.precision-edit.v1",
        "mode": mode,
        "source_image": source,
        "mask_image": mask,
        "target_canvas": {"width": width, "height": height} if mode == "outpaint" else None,
        "mask_semantics": {"white": "regenerate", "black": "preserve"},
        "placement": "center" if mode == "outpaint" else "source_aligned",
        "controls": controls,
        "network_required": False,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def load_inpaint_inputs(
    source_image: str,
    mask_image: str,
    *,
    feather_radius: float = 0.0,
    dilate_radius: int = 0,
):
    """Load, align and transform source/mask images lazily with Pillow."""
    from PIL import Image  # type: ignore

    source_path = local_image_file(source_image, "source image")
    mask_path = local_image_file(mask_image, "mask image")
    try:
        source = Image.open(source_path).convert("RGB")
        mask = Image.open(mask_path).convert("L")
    except Exception as exc:
        raise PrecisionEditError(f"failed to decode inpaint image input: {exc}") from exc
    if source.size != mask.size:
        raise PrecisionEditError(
            f"inpaint mask must match source dimensions: source={source.size}, mask={mask.size}"
        )
    extrema = mask.getextrema()
    if not extrema or extrema[1] == 0:
        raise PrecisionEditError("inpaint mask has no editable pixels; white marks the region to regenerate")
    processed = process_mask(mask, feather_radius=feather_radius, dilate_radius=dilate_radius)
    return source, processed, {
        "source_size": {"width": source.width, "height": source.height},
        "mask_semantics": {"white": "regenerate", "black": "preserve"},
        "mask_controls": {"feather_radius": float(feather_radius), "dilate_radius": int(dilate_radius)},
    }


def prepare_outpaint_canvas(
    source_image: str,
    target_width: int,
    target_height: int,
    *,
    feather_radius: float = 0.0,
    dilate_radius: int = 0,
):
    """Centre a source image on a larger canvas and create a processed outpaint mask."""
    from PIL import Image  # type: ignore

    source_path = local_image_file(source_image, "source image")
    try:
        source = Image.open(source_path).convert("RGB")
    except Exception as exc:
        raise PrecisionEditError(f"failed to decode outpaint source image: {exc}") from exc

    width, height = int(target_width), int(target_height)
    if width < source.width or height < source.height:
        raise PrecisionEditError(
            f"outpaint canvas cannot be smaller than source: source={source.size}, target={(width, height)}"
        )
    if width == source.width and height == source.height:
        raise PrecisionEditError("outpaint canvas must expand at least one source dimension")
    if not 256 <= width <= 4096 or not 256 <= height <= 4096:
        raise PrecisionEditError("outpaint canvas dimensions must be between 256 and 4096")

    left = (width - source.width) // 2
    top = (height - source.height) // 2
    canvas = Image.new("RGB", (width, height), (0, 0, 0))
    canvas.paste(source, (left, top))
    mask = Image.new("L", (width, height), 255)
    mask.paste(Image.new("L", source.size, 0), (left, top))
    processed = process_mask(mask, feather_radius=feather_radius, dilate_radius=dilate_radius)
    metadata = {
        "source_size": {"width": source.width, "height": source.height},
        "target_size": {"width": width, "height": height},
        "source_box": {
            "left": left,
            "top": top,
            "right": left + source.width,
            "bottom": top + source.height,
        },
        "mask_semantics": {"white": "regenerate", "black": "preserve"},
        "mask_controls": {"feather_radius": float(feather_radius), "dilate_radius": int(dilate_radius)},
        "placement": "center",
    }
    return canvas, processed, metadata
