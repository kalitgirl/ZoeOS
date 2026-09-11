"""Zoe ImageGen v1 closed-loop self-repair using the v1 editor."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any

from .quality_intelligence import build_targeted_repair_plan, score_pil_image
from .semantic_detector import SemanticDetectorConfig, SemanticDetectorError, detect_semantic_defects, load_semantic_detector
from .self_repair import SelfRepairError, build_bbox_mask, compare_repair_candidate, repair_prompt, repair_utility
from .v1_editor import V1EditorConfig, V1EditorError, inpaint_with_references


def _report(image: Any, detector_config: SemanticDetectorConfig, loaded: tuple[Any, Any, dict[str, Any]]) -> dict[str, Any]:
    quality = score_pil_image(image)
    semantic = detect_semantic_defects(image, config=detector_config, loaded=loaded)
    return {"quality": quality, "semantic": semantic, "utility": repair_utility(quality["score"], semantic["defects"])}


def _best(images: list[Any], detector_config: SemanticDetectorConfig, loaded: tuple[Any, Any, dict[str, Any]]):
    ranked = []
    for idx, image in enumerate(images):
        report = _report(image, detector_config, loaded)
        ranked.append((float(report["utility"]), idx, image, report))
    if not ranked:
        raise SelfRepairError("v1 repair backend returned no candidate images")
    ranked.sort(key=lambda x: (-x[0], x[1]))
    _, idx, image, report = ranked[0]
    return idx, image, report


def repair_image_closed_loop_v1(
    image: Any,
    *,
    original_prompt: str = "",
    negative_prompt: str | None = None,
    seed: int | None = None,
    max_repairs: int = 3,
    candidates_per_repair: int = 2,
    minimum_utility_gain: float = 0.005,
    identity_references: list[dict[str, Any]] | None = None,
    style_references: list[dict[str, Any]] | None = None,
    composition_reference: dict[str, Any] | None = None,
    detector_config: SemanticDetectorConfig | None = None,
    editor_config: V1EditorConfig | None = None,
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
        raise SelfRepairError(f"v1 self-repair requires a Pillow-compatible image: {exc}") from exc

    detector_config = detector_config or SemanticDetectorConfig.from_env()
    editor_config = editor_config or V1EditorConfig.from_env()
    try:
        loaded = load_semantic_detector(detector_config)
        current_report = _report(current, detector_config, loaded)
    except SemanticDetectorError as exc:
        raise SelfRepairError(str(exc)) from exc

    initial = current_report
    events: list[dict[str, Any]] = []
    accepted = 0
    with tempfile.TemporaryDirectory(prefix="zoe-imagegen-v1-repair-") as tmp:
        root = Path(tmp)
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
            source_path = root / f"source-{iteration:02d}.png"
            mask_path = root / f"mask-{iteration:02d}.png"
            current.save(source_path, "PNG")
            mask.save(mask_path, "PNG")
            task_seed = None if seed is None else int(seed) + iteration
            try:
                edited = inpaint_with_references(
                    repair_prompt(task["kind"], original_prompt),
                    source_image=str(source_path),
                    mask_image=str(mask_path),
                    identity_references=list(identity_references or []),
                    style_references=list(style_references or []),
                    composition_reference=composition_reference,
                    negative_prompt=negative_prompt,
                    seed=task_seed,
                    count=candidates_per_repair,
                    feather_radius=float(task.get("mask_feather", 8.0)),
                    dilate_radius=int(task.get("mask_dilate", 6)),
                    config=editor_config,
                )
            except V1EditorError as exc:
                raise SelfRepairError(f"v1 automatic targeted repair failed: {exc}") from exc
            selected_index, candidate, candidate_report = _best(list(edited.get("images", [])), detector_config, loaded)
            decision = compare_repair_candidate(
                before_quality=float(current_report["quality"]["score"]),
                before_defects=list(current_report["semantic"]["defects"]),
                after_quality=float(candidate_report["quality"]["score"]),
                after_defects=list(candidate_report["semantic"]["defects"]),
                minimum_utility_gain=minimum_utility_gain,
            )
            events.append({
                "iteration": iteration,
                "task": task,
                "mask_geometry": geometry,
                "seed": task_seed,
                "selected_candidate_index": selected_index,
                "decision": decision,
                "v1_editor_fingerprint_sha256": edited["provenance"]["fingerprint_sha256"],
            })
            if not decision["accepted"]:
                break
            current = candidate.convert("RGB")
            current_report = candidate_report
            accepted += 1

    payload = {
        "schema": "zoeos.imagegen.self-repair.v2",
        "ok": True,
        "image": current,
        "initial": {"quality_score": initial["quality"]["score"], "semantic_defect_count": initial["semantic"]["defect_count"], "utility": initial["utility"]},
        "final": {"quality_score": current_report["quality"]["score"], "semantic_defect_count": current_report["semantic"]["defect_count"], "utility": current_report["utility"]},
        "attempted_repairs": len(events),
        "accepted_repairs": accepted,
        "kept_original": accepted == 0,
        "events": events,
        "identity_reference_count": len(identity_references or []),
        "style_reference_count": len(style_references or []),
        "composition_reference_used": bool(composition_reference),
        "bounded_max_repairs": max_repairs,
        "detector_runtime": loaded[2],
    }
    fingerprintable = dict(payload)
    fingerprintable.pop("image", None)
    canonical = json.dumps(fingerprintable, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
