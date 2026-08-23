"""Local precision editing primitives for Zoe ImageGen v0.6.

The editor keeps image manipulation deterministic and offline. Inpainting uses
an explicit user mask where white pixels are regenerated and black pixels are
preserved. Outpainting expands the source onto a larger centred canvas and
builds that mask automatically.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class PrecisionEditError(ValueError):
    """Raised when an edit request cannot be executed precisely and locally."""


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


def build_precision_edit_plan(
    *,
    mode: str,
    source_image: str,
    mask_image: str | None = None,
    target_width: int = 1024,
    target_height: int = 1024,
) -> dict[str, Any]:
    mode = str(mode).strip().lower()
    if mode not in {"inpaint", "outpaint"}:
        raise PrecisionEditError("Precision Editor v0.6 supports inpaint and outpaint")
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

    payload = {
        "schema": "zoeos.imagegen.precision-edit.v1",
        "mode": mode,
        "source_image": source,
        "mask_image": mask,
        "target_canvas": {"width": width, "height": height} if mode == "outpaint" else None,
        "mask_semantics": {"white": "regenerate", "black": "preserve"},
        "placement": "center" if mode == "outpaint" else "source_aligned",
        "network_required": False,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def load_inpaint_inputs(source_image: str, mask_image: str):
    """Load and validate aligned source/mask images lazily with Pillow."""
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
    return source, mask, {
        "source_size": {"width": source.width, "height": source.height},
        "mask_semantics": {"white": "regenerate", "black": "preserve"},
    }


def prepare_outpaint_canvas(source_image: str, target_width: int, target_height: int):
    """Centre a source image on a larger canvas and create an outpaint mask."""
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
    preserved = Image.new("L", source.size, 0)
    mask.paste(preserved, (left, top))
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
        "placement": "center",
    }
    return canvas, mask, metadata
