"""Local quality intelligence for Zoe ImageGen v0.8.

This module deliberately separates measurable image-quality defects from
semantic defects. Resolution, exposure, contrast, entropy and edge/sharpness
can be judged locally with Pillow. Face/hand/anatomy/text defects require a
real local semantic detector and are never fabricated from heuristics.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Iterable


class QualityIntelligenceError(ValueError):
    pass


ROLE_MINIMUMS = {
    "identity": 0.55,
    "subject": 0.45,
    "style": 0.35,
    "composition": 0.40,
    "content": 0.35,
}


@dataclass(frozen=True)
class QualityMetrics:
    width: int
    height: int
    entropy: float
    contrast: float
    edge_energy: float
    clipped_black: float
    clipped_white: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "width": int(self.width),
            "height": int(self.height),
            "entropy": float(self.entropy),
            "contrast": float(self.contrast),
            "edge_energy": float(self.edge_energy),
            "clipped_black": float(self.clipped_black),
            "clipped_white": float(self.clipped_white),
        }


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def score_quality_metrics(metrics: QualityMetrics | dict[str, Any]) -> dict[str, Any]:
    if isinstance(metrics, dict):
        metrics = QualityMetrics(**metrics)
    if metrics.width <= 0 or metrics.height <= 0:
        raise QualityIntelligenceError("image dimensions must be positive")

    min_side = min(metrics.width, metrics.height)
    resolution = _clamp(min_side / 768.0)
    entropy = _clamp(metrics.entropy / 7.5)
    contrast = _clamp(metrics.contrast / 64.0)
    sharpness = _clamp(metrics.edge_energy / 32.0)
    clipping = _clamp(metrics.clipped_black + metrics.clipped_white)
    exposure = _clamp(1.0 - clipping / 0.35)

    score = (
        resolution * 0.24
        + entropy * 0.18
        + contrast * 0.16
        + sharpness * 0.27
        + exposure * 0.15
    )
    score = round(_clamp(score), 6)

    defects: list[dict[str, Any]] = []
    if min_side < 384:
        defects.append({"kind": "low_resolution", "severity": "high", "scope": "global"})
    elif min_side < 640:
        defects.append({"kind": "low_resolution", "severity": "medium", "scope": "global"})
    if metrics.entropy < 2.5:
        defects.append({"kind": "low_information", "severity": "high", "scope": "global"})
    elif metrics.entropy < 4.0:
        defects.append({"kind": "low_information", "severity": "medium", "scope": "global"})
    if metrics.edge_energy < 3.0:
        defects.append({"kind": "blur", "severity": "high", "scope": "global"})
    elif metrics.edge_energy < 7.0:
        defects.append({"kind": "blur", "severity": "medium", "scope": "global"})
    if metrics.contrast < 8.0:
        defects.append({"kind": "low_contrast", "severity": "high", "scope": "global"})
    elif metrics.contrast < 16.0:
        defects.append({"kind": "low_contrast", "severity": "medium", "scope": "global"})
    if clipping > 0.45:
        defects.append({"kind": "exposure_clipping", "severity": "high", "scope": "global"})
    elif clipping > 0.25:
        defects.append({"kind": "exposure_clipping", "severity": "medium", "scope": "global"})

    payload = {
        "schema": "zoeos.imagegen.quality-score.v1",
        "score": score,
        "components": {
            "resolution": round(resolution, 6),
            "entropy": round(entropy, 6),
            "contrast": round(contrast, 6),
            "sharpness": round(sharpness, 6),
            "exposure": round(exposure, 6),
        },
        "metrics": metrics.as_dict(),
        "defects": defects,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def _local_file(source: str) -> Path:
    raw = str(source or "").strip()
    if not raw:
        raise QualityIntelligenceError("image path must not be empty")
    if "://" in raw:
        raise QualityIntelligenceError("Quality Intelligence requires a local image file")
    path = Path(raw).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise QualityIntelligenceError(f"image file does not exist: {path}")
    return path


def metrics_from_pil(image: Any) -> QualityMetrics:
    """Extract deterministic quality metrics from an already-open Pillow image."""
    try:
        from PIL import ImageFilter, ImageStat  # type: ignore
    except Exception as exc:
        raise QualityIntelligenceError("Pillow is required for local quality scoring") from exc

    rgb = image.convert("RGB")
    gray = rgb.convert("L")
    stat = ImageStat.Stat(gray)
    contrast = float(stat.stddev[0])
    entropy = float(gray.entropy())
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_energy = float(ImageStat.Stat(edges).mean[0])
    histogram = gray.histogram()
    total = max(1, sum(histogram))
    clipped_black = sum(histogram[:6]) / total
    clipped_white = sum(histogram[-6:]) / total
    return QualityMetrics(
        width=rgb.width,
        height=rgb.height,
        entropy=entropy,
        contrast=contrast,
        edge_energy=edge_energy,
        clipped_black=clipped_black,
        clipped_white=clipped_white,
    )


def score_pil_image(image: Any) -> dict[str, Any]:
    return score_quality_metrics(metrics_from_pil(image))


def score_reference_file(source: str, role: str = "content") -> dict[str, Any]:
    role = str(role).strip().lower()
    if role not in ROLE_MINIMUMS:
        raise QualityIntelligenceError(f"unsupported reference role: {role}")
    path = _local_file(source)
    try:
        from PIL import Image  # type: ignore
        with Image.open(path) as image:
            report = score_pil_image(image)
    except QualityIntelligenceError:
        raise
    except Exception as exc:
        raise QualityIntelligenceError(f"failed to decode reference image: {exc}") from exc
    minimum = ROLE_MINIMUMS[role]
    report.update({
        "source": str(path),
        "role": role,
        "minimum_score": minimum,
        "accepted": report["score"] >= minimum,
    })
    return report


def evaluate_reference_scores(
    references: Iterable[dict[str, Any]],
    reports: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Apply already-computed quality reports to references deterministically.

    Separated from file decoding so policy/ranking logic is testable without ML
    or imaging dependencies.
    """
    refs = list(references)
    reps = list(reports)
    if len(refs) != len(reps):
        raise QualityIntelligenceError("reference/report counts must match")
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for index, (ref, report) in enumerate(zip(refs, reps)):
        role = str(ref.get("role", "content")).strip().lower()
        strength = float(ref.get("strength", 1.0))
        score = _clamp(float(report.get("score", 0.0)))
        minimum = float(report.get("minimum_score", ROLE_MINIMUMS.get(role, 0.35)))
        item = dict(ref)
        item.update({
            "quality_score": score,
            "quality_minimum": minimum,
            "quality_defects": list(report.get("defects", [])),
            "original_strength": strength,
            "quality_adjusted_strength": round(strength * (0.65 + 0.35 * score), 6),
            "index": index,
        })
        if score >= minimum:
            adjusted = dict(item)
            adjusted["strength"] = adjusted["quality_adjusted_strength"]
            accepted.append(adjusted)
        else:
            rejected.append(item)
    payload = {
        "schema": "zoeos.imagegen.reference-quality.v1",
        "accepted": accepted,
        "rejected": rejected,
        "accepted_count": len(accepted),
        "rejected_count": len(rejected),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def evaluate_reference_files(references: Iterable[dict[str, Any]]) -> dict[str, Any]:
    refs = list(references)
    reports = [score_reference_file(str(ref.get("source", "")), str(ref.get("role", "content"))) for ref in refs]
    result = evaluate_reference_scores(refs, reports)
    result["reports"] = reports
    return result


def rank_candidate_images(images: Iterable[Any]) -> dict[str, Any]:
    candidates = []
    for index, image in enumerate(images):
        report = score_pil_image(image)
        candidates.append({"index": index, "score": report["score"], "defects": report["defects"], "report": report})
    if not candidates:
        raise QualityIntelligenceError("candidate image list must not be empty")
    ranked = sorted(candidates, key=lambda item: (-item["score"], item["index"]))
    best = ranked[0]
    payload = {
        "schema": "zoeos.imagegen.candidate-ranking.v1",
        "selected_index": best["index"],
        "selected_score": best["score"],
        "selected_defects": best["defects"],
        "ranked": ranked,
        "needs_refinement": best["score"] < 0.58 or any(d.get("severity") == "high" for d in best["defects"]),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def build_targeted_repair_plan(defects: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Convert detector-supplied defect regions into deterministic repair tasks.

    Semantic regions must come from a real local detector. This function never
    invents face/hand/text boxes from global image heuristics.
    """
    tasks: list[dict[str, Any]] = []
    global_retry: list[dict[str, Any]] = []
    for index, defect in enumerate(defects):
        kind = str(defect.get("kind", "artifact"))
        bbox = defect.get("bbox")
        confidence = _clamp(float(defect.get("confidence", 1.0)))
        if bbox is None:
            global_retry.append({"kind": kind, "severity": defect.get("severity", "unknown")})
            continue
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            raise QualityIntelligenceError("semantic defect bbox must contain [left, top, right, bottom]")
        left, top, right, bottom = [int(v) for v in bbox]
        if right <= left or bottom <= top:
            raise QualityIntelligenceError("semantic defect bbox must have positive area")
        pad = 12 if kind in {"face", "hand", "text"} else 8
        tasks.append({
            "task_id": f"repair-{index:03d}",
            "kind": kind,
            "confidence": confidence,
            "bbox": [max(0, left - pad), max(0, top - pad), right + pad, bottom + pad],
            "preset": "repair",
            "mask_feather": 8.0,
            "mask_dilate": 6,
        })
    payload = {
        "schema": "zoeos.imagegen.repair-plan.v1",
        "targeted_tasks": tasks,
        "global_retry_reasons": global_retry,
        "strategy": "targeted_inpaint" if tasks else ("regenerate_candidate" if global_retry else "none"),
        "automatic_execution": False,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def semantic_detector_status(env: dict[str, str] | None = None) -> dict[str, Any]:
    env = env or os.environ
    path_raw = env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_DETECTOR_PATH", "").strip()
    if not path_raw:
        return {"configured": False, "ready": False, "path": None, "capabilities": [], "blocker": "semantic defect detector is not configured"}
    path = Path(path_raw).expanduser().resolve()
    if not path.exists():
        return {"configured": True, "ready": False, "path": str(path), "capabilities": [], "blocker": f"semantic defect detector path does not exist: {path}"}
    capabilities = [x.strip() for x in env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_CAPABILITIES", "").split(",") if x.strip()]
    return {
        "configured": True,
        "ready": bool(capabilities),
        "path": str(path),
        "capabilities": sorted(set(capabilities)),
        "blocker": None if capabilities else "semantic defect capabilities are not declared",
    }
