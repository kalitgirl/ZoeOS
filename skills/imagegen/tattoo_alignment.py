"""Deterministic tattoo reference alignment for Zoe ImageGen v1.0.3.

The alignment layer normalizes modest viewpoint differences before tattoo
similarity scoring. It searches a bounded local transform grid covering
rotation, horizontal aspect, shear and keystone distortion. Mirroring is never
used because flipping a tattoo would change its identity. This is not a claim
of full cylindrical skin unwrapping; it is an affine/projective approximation.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from typing import Any


class TattooAlignmentError(RuntimeError):
    pass


DEFAULT_ALIGNMENT_MAX_CANDIDATES = 81
_ROTATIONS = (-18.0, -9.0, 0.0, 9.0, 18.0)
_ASPECTS = (0.90, 1.0, 1.10)
_SHEARS = (-0.12, 0.0, 0.12)
_KEYSTONES = (-0.10, 0.0, 0.10)


def tattoo_alignment_status() -> dict[str, Any]:
    pillow = importlib.util.find_spec("PIL") is not None
    return {
        "ready": pillow,
        "runtime": "local_pillow_affine_keystone_grid",
        "offline": True,
        "mirror_allowed": False,
        "full_cylindrical_unwrap": False,
        "default_max_candidates": DEFAULT_ALIGNMENT_MAX_CANDIDATES,
        "blockers": [] if pillow else ["python package 'Pillow' is not installed"],
    }


def _transform_cost(rotation: float, aspect_x: float, shear_x: float, keystone: float) -> float:
    return round(
        (abs(float(rotation)) / 18.0)
        + (abs(float(aspect_x) - 1.0) / 0.10)
        + (abs(float(shear_x)) / 0.12)
        + (abs(float(keystone)) / 0.10),
        6,
    )


def build_alignment_candidates(max_candidates: int = DEFAULT_ALIGNMENT_MAX_CANDIDATES) -> list[dict[str, Any]]:
    limit = max(1, min(243, int(max_candidates)))
    candidates: list[dict[str, Any]] = []
    for rotation in _ROTATIONS:
        for aspect_x in _ASPECTS:
            for shear_x in _SHEARS:
                for keystone in _KEYSTONES:
                    candidates.append(
                        {
                            "rotation_degrees": rotation,
                            "aspect_x": aspect_x,
                            "shear_x": shear_x,
                            "keystone": keystone,
                            "mirror": False,
                            "transform_cost": _transform_cost(rotation, aspect_x, shear_x, keystone),
                        }
                    )
    candidates.sort(
        key=lambda item: (
            item["transform_cost"],
            abs(item["rotation_degrees"]),
            abs(item["aspect_x"] - 1.0),
            abs(item["shear_x"]),
            abs(item["keystone"]),
            item["rotation_degrees"],
            item["aspect_x"],
            item["shear_x"],
            item["keystone"],
        )
    )
    for index, item in enumerate(candidates[:limit]):
        item["candidate_index"] = index
    return candidates[:limit]


def alignment_search_contract(max_candidates: int = DEFAULT_ALIGNMENT_MAX_CANDIDATES) -> dict[str, Any]:
    candidates = build_alignment_candidates(max_candidates)
    payload = {
        "schema": "zoeos.imagegen.tattoo-alignment-contract.v1",
        "method": "deterministic_affine_keystone_grid",
        "candidate_count": len(candidates),
        "mirror_allowed": False,
        "full_cylindrical_unwrap": False,
        "transform_axes": ["rotation_degrees", "aspect_x", "shear_x", "keystone"],
        "identity_candidate_first": bool(candidates and candidates[0]["transform_cost"] == 0.0),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def select_best_alignment_candidate(scored_candidates: list[dict[str, Any]]) -> dict[str, Any]:
    if not scored_candidates:
        raise TattooAlignmentError("alignment candidate scores must not be empty")
    normalized = []
    for index, item in enumerate(scored_candidates):
        candidate = dict(item.get("candidate") or {})
        score = max(0.0, min(1.0, float(item.get("score", 0.0))))
        normalized.append({"candidate": candidate, "score": score, "input_index": index})
    normalized.sort(
        key=lambda item: (
            -item["score"],
            float(item["candidate"].get("transform_cost", 999.0)),
            int(item["candidate"].get("candidate_index", item["input_index"])),
        )
    )
    return normalized[0]


def _vector(image: Any) -> list[float]:
    return [float(v) / 255.0 for v in image.getdata()]


def _similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    return max(0.0, 1.0 - (sum(abs(x - y) for x, y in zip(a, b)) / len(a)))


def _structural_score(subject_gray: Any, reference_gray: Any) -> float:
    from PIL import ImageFilter, ImageOps  # type: ignore

    subject_edge = ImageOps.autocontrast(subject_gray.filter(ImageFilter.FIND_EDGES))
    reference_edge = ImageOps.autocontrast(reference_gray.filter(ImageFilter.FIND_EDGES))
    edge = _similarity(_vector(subject_edge), _vector(reference_edge))
    tone = _similarity(_vector(subject_gray), _vector(reference_gray))
    return max(0.0, min(1.0, (0.72 * edge) + (0.28 * tone)))


def _apply_candidate(reference_gray: Any, candidate: dict[str, Any], size: int):
    from PIL import Image, ImageOps  # type: ignore

    image = ImageOps.fit(reference_gray, (size, size), method=Image.Resampling.LANCZOS)
    rotation = float(candidate["rotation_degrees"])
    if rotation:
        image = image.rotate(rotation, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=255)

    aspect_x = float(candidate["aspect_x"])
    shear_x = float(candidate["shear_x"])
    cx = size / 2.0
    cy = size / 2.0
    a = 1.0 / aspect_x
    b = shear_x
    c = cx - (a * cx) - (b * cy)
    image = image.transform(
        (size, size),
        Image.Transform.AFFINE,
        (a, b, c, 0.0, 1.0, 0.0),
        resample=Image.Resampling.BICUBIC,
        fillcolor=255,
    )

    keystone = float(candidate["keystone"])
    if keystone:
        inset = max(0.0, min(size * 0.22, abs(keystone) * size))
        if keystone > 0:
            quad = (inset, 0.0, 0.0, float(size), float(size), float(size), float(size) - inset, 0.0)
        else:
            quad = (0.0, 0.0, inset, float(size), float(size) - inset, float(size), float(size), 0.0)
        image = image.transform(
            (size, size),
            Image.Transform.QUAD,
            quad,
            resample=Image.Resampling.BICUBIC,
            fillcolor=255,
        )
    return ImageOps.autocontrast(image)


def align_reference_to_subject(
    reference: Any,
    subject_crop: Any,
    *,
    sample_size: int = 128,
    max_candidates: int = DEFAULT_ALIGNMENT_MAX_CANDIDATES,
) -> dict[str, Any]:
    try:
        from PIL import Image, ImageOps  # type: ignore
    except Exception as exc:
        raise TattooAlignmentError("Pillow is required for tattoo perspective alignment") from exc

    size = max(32, min(256, int(sample_size)))
    try:
        subject_gray = ImageOps.autocontrast(subject_crop.convert("L")).resize((size, size), Image.Resampling.LANCZOS)
        reference_gray = ImageOps.autocontrast(reference.convert("L")).resize((size, size), Image.Resampling.LANCZOS)
    except Exception as exc:
        raise TattooAlignmentError(f"tattoo alignment requires Pillow-compatible images: {exc}") from exc

    candidates = build_alignment_candidates(max_candidates)
    scored = []
    aligned_images: dict[int, Any] = {}
    baseline_score = None
    for candidate in candidates:
        aligned = _apply_candidate(reference_gray, candidate, size)
        score = _structural_score(subject_gray, aligned)
        idx = int(candidate["candidate_index"])
        aligned_images[idx] = aligned
        scored.append({"candidate": candidate, "score": score})
        if candidate["transform_cost"] == 0.0 and baseline_score is None:
            baseline_score = score

    best = select_best_alignment_candidate(scored)
    best_candidate = best["candidate"]
    best_score = float(best["score"])
    baseline = best_score if baseline_score is None else float(baseline_score)
    report = {
        "schema": "zoeos.imagegen.tattoo-alignment.v1",
        "method": "deterministic_affine_keystone_grid",
        "candidate_count": len(candidates),
        "baseline_score": round(baseline, 6),
        "aligned_score": round(best_score, 6),
        "improvement": round(best_score - baseline, 6),
        "best_transform": best_candidate,
        "mirror_used": False,
        "full_cylindrical_unwrap": False,
        "offline": True,
    }
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    report["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {"image": aligned_images[int(best_candidate["candidate_index"])], "report": report}
