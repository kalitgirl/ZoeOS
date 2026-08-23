"""Local tattoo reference-similarity verification for Zoe ImageGen v1.0.3.

The verifier is local and deterministic. It compares only the explicit tattoo
target region against its supplied reference and never upgrades a weak result
into an "exact" claim. Before scoring, the reference is aligned through the
bounded v1.0.3 rotation/aspect/shear/keystone search. Pillow is imported lazily
so contract tests remain dependency-free.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

from .tattoo_alignment import align_reference_to_subject, tattoo_alignment_status


class TattooSimilarityError(RuntimeError):
    pass


DEFAULT_TATTOO_SIMILARITY_THRESHOLD = 0.84
DEFAULT_TATTOO_SIMILARITY_RETRIES = 2


def normalize_similarity_threshold(value: float | int | str | None = None) -> float:
    threshold = DEFAULT_TATTOO_SIMILARITY_THRESHOLD if value is None else float(value)
    if not 0.5 <= threshold <= 0.99:
        raise TattooSimilarityError("tattoo similarity threshold must be between 0.50 and 0.99")
    return threshold


def tattoo_retry_seed(seed: int | None, target_index: int, retry_index: int) -> int | None:
    if seed is None:
        return None
    return int(seed) + 3000 + (int(target_index) * 100) + int(retry_index)


def tattoo_similarity_decision(
    score: float,
    *,
    threshold: float = DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
    attempt: int = 0,
    max_retries: int = DEFAULT_TATTOO_SIMILARITY_RETRIES,
) -> dict[str, Any]:
    threshold = normalize_similarity_threshold(threshold)
    score = max(0.0, min(1.0, float(score)))
    attempt = max(0, int(attempt))
    max_retries = max(0, min(6, int(max_retries)))
    verified = score >= threshold
    should_retry = (not verified) and attempt < max_retries
    return {
        "verified": verified,
        "score": score,
        "threshold": threshold,
        "attempt": attempt,
        "max_retries": max_retries,
        "should_retry": should_retry,
        "exhausted": (not verified) and not should_retry,
    }


def tattoo_similarity_status() -> dict[str, Any]:
    pillow = importlib.util.find_spec("PIL") is not None
    alignment = tattoo_alignment_status()
    blockers = [] if pillow else ["python package 'Pillow' is not installed"]
    blockers.extend([item for item in alignment.get("blockers", []) if item not in blockers])
    return {
        "ready": not blockers,
        "runtime": "local_pillow_perspective_aligned_structural_tattoo_verifier",
        "offline": True,
        "default_threshold": DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
        "default_retries": DEFAULT_TATTOO_SIMILARITY_RETRIES,
        "alignment": alignment,
        "blockers": blockers,
    }


def _bbox(value: Any, width: int, height: int) -> tuple[int, int, int, int]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise TattooSimilarityError("tattoo bbox must contain [left, top, right, bottom]")
    left, top, right, bottom = [int(v) for v in value]
    left = max(0, min(width - 1, left)); top = max(0, min(height - 1, top))
    right = max(left + 1, min(width, right)); bottom = max(top + 1, min(height, bottom))
    return left, top, right, bottom


def _vector(image: Any) -> list[float]:
    return [float(v) / 255.0 for v in image.getdata()]


def _similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    return max(0.0, 1.0 - (sum(abs(x - y) for x, y in zip(a, b)) / len(a)))


def _ink_coverage(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(1 for value in values if value < 0.48) / len(values)


def compare_tattoo_region(
    image: Any,
    reference_source: str,
    bbox: list[int] | tuple[int, int, int, int],
    *,
    sample_size: int = 128,
    alignment_max_candidates: int = 81,
) -> dict[str, Any]:
    try:
        from PIL import Image, ImageFilter, ImageOps  # type: ignore
    except Exception as exc:
        raise TattooSimilarityError("Pillow is required for tattoo similarity verification") from exc

    try:
        subject = image.convert("RGB")
    except Exception as exc:
        raise TattooSimilarityError(f"tattoo verifier requires a Pillow-compatible subject image: {exc}") from exc
    ref_path = Path(str(reference_source)).expanduser().resolve()
    if not ref_path.exists() or not ref_path.is_file():
        raise TattooSimilarityError(f"tattoo reference file does not exist: {ref_path}")
    try:
        reference = Image.open(ref_path).convert("RGB")
    except Exception as exc:
        raise TattooSimilarityError(f"failed to decode tattoo reference: {exc}") from exc

    left, top, right, bottom = _bbox(bbox, *subject.size)
    crop = subject.crop((left, top, right, bottom))
    size = max(32, min(256, int(sample_size)))
    crop_gray = ImageOps.autocontrast(crop.convert("L")).resize((size, size), Image.Resampling.LANCZOS)

    try:
        aligned = align_reference_to_subject(reference, crop, sample_size=size, max_candidates=alignment_max_candidates)
    except Exception as exc:
        raise TattooSimilarityError(f"tattoo reference alignment failed: {exc}") from exc
    ref_gray = aligned["image"]
    alignment_report = aligned["report"]

    crop_edge = ImageOps.autocontrast(crop_gray.filter(ImageFilter.FIND_EDGES))
    ref_edge = ImageOps.autocontrast(ref_gray.filter(ImageFilter.FIND_EDGES))
    crop_values = _vector(crop_gray); ref_values = _vector(ref_gray)
    crop_edges = _vector(crop_edge); ref_edges = _vector(ref_edge)
    tone_similarity = _similarity(crop_values, ref_values)
    edge_similarity = _similarity(crop_edges, ref_edges)
    crop_ink = _ink_coverage(crop_values); ref_ink = _ink_coverage(ref_values)
    ink_similarity = max(0.0, 1.0 - abs(crop_ink - ref_ink))
    score = max(0.0, min(1.0, (0.50 * edge_similarity) + (0.30 * tone_similarity) + (0.20 * ink_similarity)))

    report = {
        "schema": "zoeos.imagegen.tattoo-similarity.v2",
        "reference_source": str(ref_path),
        "bbox": {"left": left, "top": top, "right": right, "bottom": bottom},
        "sample_size": size,
        "score": round(score, 6),
        "metrics": {
            "edge_similarity": round(edge_similarity, 6),
            "tone_similarity": round(tone_similarity, 6),
            "ink_coverage_similarity": round(ink_similarity, 6),
            "subject_ink_coverage": round(crop_ink, 6),
            "reference_ink_coverage": round(ref_ink, 6),
        },
        "alignment": alignment_report,
        "method": "perspective_aligned_grayscale_edge_tone_ink",
        "mirror_used": False,
        "full_cylindrical_unwrap": False,
        "offline": True,
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    report["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return report


def verify_tattoo_targets(
    image: Any,
    targets: list[dict[str, Any]],
    *,
    threshold: float = DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
) -> dict[str, Any]:
    threshold = normalize_similarity_threshold(threshold)
    results = []
    for target in targets:
        report = compare_tattoo_region(image, str(target["reference_source"]), target["bbox"])
        decision = tattoo_similarity_decision(report["score"], threshold=threshold, attempt=0, max_retries=0)
        results.append({"target_id": str(target.get("target_id", "tattoo")), "report": report, "decision": decision})
    payload = {
        "schema": "zoeos.imagegen.tattoo-verification.v2",
        "threshold": threshold,
        "targets": results,
        "all_verified": all(item["decision"]["verified"] for item in results),
        "alignment_enabled": True,
        "mirror_allowed": False,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
