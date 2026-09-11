"""Closed-loop local self-repair for Zoe ImageGen v0.9.

The loop performs semantic inspection, builds deterministic repair masks,
executes local inpainting, re-inspects the candidate and only accepts a repair
when the semantic/quality utility improves. It is bounded by max_repairs and
keeps the original image when a repair makes the result worse.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any

from .quality_intelligence import build_targeted_repair_plan, score_pil_image
from .semantic_detector import (
    SemanticDetectorConfig,
    SemanticDetectorError,
    detect_semantic_defects,
    load_semantic_detector,
    semantic_detector_status,
)


class SelfRepairError(RuntimeError):
    pass


SEVERITY_WEIGHT = {"low": 0.45, "medium": 0.75, "high": 1.0}


def semantic_penalty(defects: list[dict[str, Any]]) -> float:
    penalty = 0.0
    for defect in defects:
        confidence = max(0.0, min(1.0, float(defect.get("confidence", 0.0))))
        severity = SEVERITY_WEIGHT.get(str(defect.get("severity", "medium")).lower(), 0.75)
        penalty += confidence * severity * 0.12
    return round(min(0.60, penalty), 6)


def repair_utility(quality_score: float, defects: list[dict[str, Any]]) -> float:
    return round(max(-1.0, min(1.0, float(quality_score) - semantic_penalty(defects))), 6)


def compare_repair_candidate(
    *,
    before_quality: float,
    before_defects: list[dict[str, Any]],
    after_quality: float,
    after_defects: list[dict[str, Any]],
    minimum_utility_gain: float = 0.005,
) -> dict[str, Any]:
    before_utility = repair_utility(before_quality, before_defects)
    after_utility = repair_utility(after_quality, after_defects)
    utility_gain = round(after_utility - before_utility, 6)
    defect_reduction = len(before_defects) - len(after_defects)
    semantic_win = defect_reduction > 0 and float(after_quality) >= float(before_quality) - 0.04
    accepted = utility_gain >= float(minimum_utility_gain) or semantic_win
    return {
        "before_utility": before_utility,
        "after_utility": after_utility,
        "utility_gain": utility_gain,
        "defect_reduction": defect_reduction,
        "accepted": bool(accepted),
        "reason": "utility_improved" if utility_gain >= float(minimum_utility_gain) else ("semantic_defects_reduced" if semantic_win else "no_verified_improvement"),
    }


def bbox_mask_geometry(
    bbox: list[int] | tuple[int, int, int, int],
    *,
    width: int,
    height: int,
) -> dict[str, int]:
    if len(bbox) != 4:
        raise SelfRepairError("repair bbox must contain four coordinates")
    left, top, right, bottom = [int(v) for v in bbox]
    left = max(0, min(int(width) - 1, left))
    top = max(0, min(int(height) - 1, top))
    right = max(left + 1, min(int(width), right))
    bottom = max(top + 1, min(int(height), bottom))
    return {"left": left, "top": top, "right": right, "bottom": bottom}


def build_bbox_mask(image: Any, bbox: list[int] | tuple[int, int, int, int]):
    try:
        from PIL import Image, ImageDraw  # type: ignore
    except Exception as exc:
        raise SelfRepairError("Pillow is required for local self-repair masks") from exc
    try:
        width, height = image.size
    except Exception as exc:
        raise SelfRepairError(f"repair mask requires a Pillow-compatible image: {exc}") from exc
    geometry = bbox_mask_geometry(bbox, width=width, height=height)
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    draw.rectangle(
        [geometry["left"], geometry["top"], geometry["right"] - 1, geometry["bottom"] - 1],
        fill=255,
    )
    return mask, geometry


def repair_prompt(kind: str, original_prompt: str) -> str:
    kind = str(kind or "artifact").strip().lower()
    instructions = {
        "face": "Repair the marked face region so facial anatomy, eyes, mouth, skin continuity and perspective look natural while preserving identity.",
        "hand": "Repair the marked hand region so finger count, joints, pose, scale and contact geometry look anatomically natural.",
        "anatomy": "Repair the marked anatomy region so body structure, limb continuity, proportions, pose and perspective are physically coherent.",
        "text": "Repair only the marked text region so the lettering is clean, legible and spatially consistent with the image.",
    }
    base = instructions.get(kind, "Repair the marked visual artifact naturally while preserving the surrounding image.")
    source_context = str(original_prompt or "").strip()
    return base + (f" Preserve the original scene intent: {source_context}" if source_context else "")


def self_repair_status(env: dict[str, str] | None = None) -> dict[str, Any]:
    import os

    env = env or os.environ
    detector = semantic_detector_status(env=env)
    inpaint_path = env.get("ZOEIMAGEGEN_INPAINT_MODEL_PATH", "").strip()
    blockers = list(detector.get("blockers", []))
    if not inpaint_path:
        blockers.append("ZOEIMAGEGEN_INPAINT_MODEL_PATH is not configured")
    else:
        path = Path(inpaint_path).expanduser().resolve()
        if not path.exists() or not path.is_dir():
            blockers.append(f"local inpaint model path is not a directory: {path}")
    return {
        "ready": not blockers,
        "semantic_detector": detector,
        "inpaint_model_path": str(Path(inpaint_path).expanduser()) if inpaint_path else None,
        "blockers": blockers,
        "automatic_execution": True,
        "bounded": True,
    }


def _report(image: Any, detector_config: SemanticDetectorConfig, loaded_detector: tuple[Any, Any, dict[str, Any]]) -> dict[str, Any]:
    quality = score_pil_image(image)
    semantic = detect_semantic_defects(image, config=detector_config, loaded=loaded_detector)
    utility = repair_utility(quality["score"], semantic["defects"])
    return {"quality": quality, "semantic": semantic, "utility": utility}


def _select_candidate(images: list[Any], detector_config: SemanticDetectorConfig, loaded_detector: tuple[Any, Any, dict[str, Any]]) -> tuple[int, Any, dict[str, Any]]:
    if not images:
        raise SelfRepairError("repair backend returned no candidate images")
    ranked: list[tuple[float, int, Any, dict[str, Any]]] = []
    for index, image in enumerate(images):
        report = _report(image, detector_config, loaded_detector)
        ranked.append((float(report["utility"]), index, image, report))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    _, index, image, report = ranked[0]
    return index, image, report


def repair_image_closed_loop(
    image: Any,
    *,
    original_prompt: str = "",
    negative_prompt: str | None = None,
    seed: int | None = None,
    max_repairs: int = 3,
    candidates_per_repair: int = 2,
    minimum_utility_gain: float = 0.005,
    identity_reference: dict[str, Any] | None = None,
    style_reference: dict[str, Any] | None = None,
    detector_config: SemanticDetectorConfig | None = None,
    local_model_config: Any | None = None,
) -> dict[str, Any]:
    max_repairs = int(max_repairs)
    candidates_per_repair = int(candidates_per_repair)
    if not 0 <= max_repairs <= 8:
        raise SelfRepairError("max_repairs must be between 0 and 8")
    if not 1 <= candidates_per_repair <= 4:
        raise SelfRepairError("candidates_per_repair must be between 1 and 4")
    try:
        current = image.convert("RGB")
    except Exception as exc:
        raise SelfRepairError(f"self-repair requires a Pillow-compatible image: {exc}") from exc

    detector_config = detector_config or SemanticDetectorConfig.from_env()
    try:
        loaded_detector = load_semantic_detector(detector_config)
    except SemanticDetectorError as exc:
        raise SelfRepairError(str(exc)) from exc

    try:
        current_report = _report(current, detector_config, loaded_detector)
    except SemanticDetectorError as exc:
        raise SelfRepairError(str(exc)) from exc
    initial_report = current_report
    events: list[dict[str, Any]] = []
    accepted_repairs = 0

    from .local_backend import LocalBackendError, LocalModelConfig, inpaint_image
    config = local_model_config or LocalModelConfig.from_env()
    if not config.inpaint_model_path:
        raise SelfRepairError("ZOEIMAGEGEN_INPAINT_MODEL_PATH is not configured")

    with tempfile.TemporaryDirectory(prefix="zoe-imagegen-repair-") as tmp:
        tmp_path = Path(tmp)
        for iteration in range(max_repairs):
            defects = list(current_report["semantic"]["defects"])
            if not defects:
                break
            plan = build_targeted_repair_plan(defects)
            tasks = list(plan["targeted_tasks"])
            if not tasks:
                break
            task = tasks[0]
            mask, geometry = build_bbox_mask(current, task["bbox"])
            source_path = tmp_path / f"source-{iteration:02d}.png"
            mask_path = tmp_path / f"mask-{iteration:02d}.png"
            current.save(source_path, format="PNG")
            mask.save(mask_path, format="PNG")
            task_seed = None if seed is None else int(seed) + iteration
            prompt = repair_prompt(task["kind"], original_prompt)
            try:
                edited = inpaint_image(
                    prompt,
                    source_image=str(source_path),
                    mask_image=str(mask_path),
                    negative_prompt=negative_prompt,
                    seed=task_seed,
                    count=candidates_per_repair,
                    identity_reference=identity_reference,
                    style_reference=style_reference,
                    preset="repair",
                    feather_radius=float(task.get("mask_feather", 8.0)),
                    dilate_radius=int(task.get("mask_dilate", 6)),
                    config=config,
                )
            except LocalBackendError as exc:
                raise SelfRepairError(f"automatic targeted repair failed: {exc}") from exc
            try:
                selected_index, candidate, candidate_report = _select_candidate(
                    list(edited.get("images", [])), detector_config, loaded_detector
                )
            except SemanticDetectorError as exc:
                raise SelfRepairError(str(exc)) from exc
            decision = compare_repair_candidate(
                before_quality=float(current_report["quality"]["score"]),
                before_defects=list(current_report["semantic"]["defects"]),
                after_quality=float(candidate_report["quality"]["score"]),
                after_defects=list(candidate_report["semantic"]["defects"]),
                minimum_utility_gain=minimum_utility_gain,
            )
            event = {
                "iteration": iteration,
                "task": task,
                "mask_geometry": geometry,
                "seed": task_seed,
                "candidate_count": len(edited.get("images", [])),
                "selected_candidate_index": selected_index,
                "before": {
                    "quality_score": current_report["quality"]["score"],
                    "semantic_defect_count": current_report["semantic"]["defect_count"],
                    "utility": current_report["utility"],
                },
                "candidate": {
                    "quality_score": candidate_report["quality"]["score"],
                    "semantic_defect_count": candidate_report["semantic"]["defect_count"],
                    "utility": candidate_report["utility"],
                },
                "decision": decision,
            }
            events.append(event)
            if decision["accepted"]:
                current = candidate.convert("RGB")
                current_report = candidate_report
                accepted_repairs += 1
            else:
                # The highest-priority attempted repair did not verify as an
                # improvement. Stop instead of degrading or thrashing the image.
                break

    payload = {
        "schema": "zoeos.imagegen.self-repair.v1",
        "ok": True,
        "image": current,
        "initial": {
            "quality_score": initial_report["quality"]["score"],
            "semantic_defect_count": initial_report["semantic"]["defect_count"],
            "utility": initial_report["utility"],
            "semantic_fingerprint_sha256": initial_report["semantic"]["fingerprint_sha256"],
        },
        "final": {
            "quality_score": current_report["quality"]["score"],
            "semantic_defect_count": current_report["semantic"]["defect_count"],
            "utility": current_report["utility"],
            "semantic_fingerprint_sha256": current_report["semantic"]["fingerprint_sha256"],
        },
        "attempted_repairs": len(events),
        "accepted_repairs": accepted_repairs,
        "events": events,
        "kept_original": accepted_repairs == 0,
        "bounded_max_repairs": max_repairs,
        "detector_runtime": loaded_detector[2],
    }
    fingerprintable = dict(payload)
    fingerprintable.pop("image", None)
    canonical = json.dumps(fingerprintable, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
