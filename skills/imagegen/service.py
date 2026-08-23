"""Zoe ImageGen v1.0.2 service entrypoint."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .runner import main as runner_main
from .quality_intelligence import rank_candidate_images
from .semantic_detector import SemanticDetectorConfig, SemanticDetectorError, detect_semantic_defects, semantic_detector_status
from .self_repair import SelfRepairError, repair_image_closed_loop, self_repair_status
from .v1_self_repair import repair_image_closed_loop_v1
from .v1_editor import v1_editor_status
from .model_profiles import list_profiles, preferred_stack_status, profile_status
from .benchmark import benchmark_definition, evaluate_scorecard, v1_acceptance_status
from .tattoo_detailing import TattooDetailError, apply_tattoo_detailing, build_tattoo_detail_plan, tattoo_detail_status
from .tattoo_similarity import TattooSimilarityError, tattoo_similarity_status, verify_tattoo_targets


def _local_image(path_raw: str):
    raw = str(path_raw or "").strip()
    if not raw or "://" in raw:
        raise ValueError("quality action requires a local image file")
    path = Path(raw).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise ValueError(f"image file does not exist: {path}")
    from PIL import Image  # type: ignore
    try:
        return Image.open(path).convert("RGB")
    except Exception as exc:
        raise ValueError(f"failed to decode image: {exc}") from exc


def _edit_references(result: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
    lock = result.get("reference_lock") or {}
    identity = list((lock.get("identity") or {}).get("fusion_inputs") or [])
    style = list((lock.get("style") or {}).get("fusion_inputs") or [])
    composition = (lock.get("composition") or {}).get("primary")
    return identity, style, composition


def _direct_quality_action(payload: dict[str, Any]) -> dict[str, Any] | None:
    action = str(payload.get("quality_action", "")).strip().lower()
    if not action:
        return None
    if action == "status":
        return {
            "ok": True,
            "semantic_detector": semantic_detector_status(),
            "self_repair": self_repair_status(),
            "v1_editor": v1_editor_status(),
            "tattoo_detail": tattoo_detail_status(),
            "tattoo_similarity": tattoo_similarity_status(),
            "preferred_model_stack": preferred_stack_status(),
        }
    if action == "model_profiles":
        return {"ok": True, "profiles": list_profiles(), "preferred_stack": preferred_stack_status()}
    if action == "model_profile_status":
        try:
            return {"ok": True, "profile_status": profile_status(str(payload.get("profile_id", "")))}
        except Exception as exc:
            return {"ok": False, "blocker": str(exc)}
    if action == "benchmark_definition":
        return {"ok": True, "benchmark": benchmark_definition()}
    if action == "benchmark_evaluate":
        scores = payload.get("scores") or {}
        if not isinstance(scores, dict):
            return {"ok": False, "blocker": "benchmark scores must be an object"}
        result = evaluate_scorecard(scores, profile_id=str(payload.get("profile_id", "preferred-v1-stack")))
        return {"ok": True, "benchmark_result": result}
    if action == "v1_acceptance":
        scores = payload.get("scores") or {}
        if not isinstance(scores, dict):
            return {"ok": False, "blocker": "acceptance scores must be an object"}
        preferred = preferred_stack_status(); editor = v1_editor_status()
        acceptance = v1_acceptance_status(scorecard=scores, profile_ready=bool(preferred["ready"]), offline_runtime_ready=bool(editor["ready"] and editor.get("offline_by_default", False)), contract_tests_green=bool(payload.get("contract_tests_green", False)))
        return {"ok": True, "acceptance": acceptance, "preferred_stack": preferred, "v1_editor": editor}
    if action == "tattoo_detail_plan":
        try:
            plan = build_tattoo_detail_plan(
                list(payload.get("tattoo_targets", []) or []),
                str(payload.get("prompt", "")),
                similarity_threshold=float(payload.get("tattoo_similarity_threshold", 0.84)),
                max_similarity_retries=int(payload.get("tattoo_similarity_retries", 2)),
            )
            return {"ok": True, "tattoo_detail_plan": plan, "tattoo_detail_status": tattoo_detail_status()}
        except (TattooDetailError, TattooSimilarityError) as exc:
            return {"ok": False, "blocker": str(exc)}
    if action == "tattoo_verify":
        try:
            image = _local_image(str(payload.get("source_image", "")))
            verification = verify_tattoo_targets(image, list(payload.get("tattoo_targets", []) or []), threshold=float(payload.get("tattoo_similarity_threshold", 0.84)))
            return {"ok": True, "tattoo_verification": verification}
        except (ValueError, TattooSimilarityError, KeyError) as exc:
            return {"ok": False, "blocker": str(exc)}
    if action == "tattoo_detail":
        try:
            image = _local_image(str(payload.get("source_image", "")))
            detailed = apply_tattoo_detailing(
                image,
                list(payload.get("tattoo_targets", []) or []),
                original_prompt=str(payload.get("prompt", "")),
                negative_prompt=payload.get("negative_prompt"),
                seed=payload.get("seed"),
                identity_references=list(payload.get("identity_references", []) or []),
                style_references=list(payload.get("style_references", []) or []),
                similarity_threshold=float(payload.get("tattoo_similarity_threshold", 0.84)),
                max_similarity_retries=int(payload.get("tattoo_similarity_retries", 2)),
            )
            return {"ok": True, "images": [detailed["image"]], "tattoo_detail": detailed}
        except (ValueError, TattooDetailError, TattooSimilarityError) as exc:
            return {"ok": False, "blocker": str(exc)}
    if action == "semantic_detect":
        try:
            image = _local_image(str(payload.get("source_image", ""))); config = SemanticDetectorConfig.from_env(); report = detect_semantic_defects(image, config=config)
            return {"ok": True, "semantic_detection": report}
        except (ValueError, SemanticDetectorError) as exc:
            return {"ok": False, "blocker": str(exc)}
    if action == "self_repair":
        try:
            image = _local_image(str(payload.get("source_image", "")))
            repaired = repair_image_closed_loop_v1(image, original_prompt=str(payload.get("prompt", "")), negative_prompt=payload.get("negative_prompt"), seed=payload.get("seed"), max_repairs=int(payload.get("auto_repair_max", 3)), candidates_per_repair=int(payload.get("auto_repair_candidates", 2)), minimum_utility_gain=float(payload.get("auto_repair_min_gain", 0.005)))
            return {"ok": True, "images": [repaired["image"]], "self_repair": repaired}
        except (ValueError, SelfRepairError) as exc:
            return {"ok": False, "blocker": str(exc)}
    return {"ok": False, "blocker": f"unsupported quality_action: {action}"}


def _apply_auto_repair(result: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    if not bool(payload.get("auto_repair", False)):
        return result
    legacy_status = self_repair_status(); editor_status = v1_editor_status()
    result["self_repair_status"] = legacy_status; result["v1_editor_status"] = editor_status
    if not bool(payload.get("execute", False)):
        result["auto_repair_ready"] = bool(legacy_status["ready"] or editor_status["ready"]); return result
    if not result.get("ok"): return result
    images = list(result.get("images", []) or [])
    if not images: return result | {"ok": False, "blocker": "auto_repair requested but image backend returned no images"}
    ranking = rank_candidate_images(images); selected = images[int(ranking["selected_index"])]
    identity_refs, style_refs, composition_ref = _edit_references(result)
    use_v1 = bool(editor_status["ready"]); requires_v1 = bool(len(identity_refs) > 1 or len(style_refs) > 1 or composition_ref)
    if requires_v1 and not use_v1:
        return result | {"ok": False, "generation_or_edit_completed": True, "candidate_ranking": ranking, "blocker": "v1 multi-reference/composition self-repair requested but v1 editor is not ready: " + "; ".join(editor_status.get("blockers", []))}
    try:
        if use_v1:
            repaired = repair_image_closed_loop_v1(selected, original_prompt=str(payload.get("prompt", "")), negative_prompt=payload.get("negative_prompt"), seed=payload.get("seed"), max_repairs=int(payload.get("auto_repair_max", 3)), candidates_per_repair=int(payload.get("auto_repair_candidates", 2)), minimum_utility_gain=float(payload.get("auto_repair_min_gain", 0.005)), identity_references=identity_refs, style_references=style_refs, composition_reference=composition_ref)
        else:
            if not legacy_status["ready"]: return result | {"ok": False, "generation_or_edit_completed": True, "blocker": "auto_repair requested but local self-repair runtime is not ready: " + "; ".join(legacy_status["blockers"])}
            repaired = repair_image_closed_loop(selected, original_prompt=str(payload.get("prompt", "")), negative_prompt=payload.get("negative_prompt"), seed=payload.get("seed"), max_repairs=int(payload.get("auto_repair_max", 3)), candidates_per_repair=int(payload.get("auto_repair_candidates", 2)), minimum_utility_gain=float(payload.get("auto_repair_min_gain", 0.005)), identity_reference=identity_refs[0] if identity_refs else None, style_reference=style_refs[0] if style_refs else None)
    except SelfRepairError as exc:
        return result | {"ok": False, "generation_or_edit_completed": True, "candidate_ranking": ranking, "blocker": str(exc)}
    result["candidate_ranking_before_self_repair"] = ranking; result["self_repair"] = repaired; result["images"] = [repaired["image"]]
    result.setdefault("provenance", {}).update({"self_repair_schema": repaired["schema"], "self_repair_fingerprint_sha256": repaired["fingerprint_sha256"], "self_repair_attempted": repaired["attempted_repairs"], "self_repair_accepted": repaired["accepted_repairs"], "self_repair_kept_original": repaired["kept_original"], "v1_multi_reference_repair": bool(use_v1), "identity_reference_count": len(identity_refs), "style_reference_count": len(style_refs), "composition_reference_preserved": bool(composition_ref)})
    return result


def _apply_tattoo_detail(result: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    targets = list(payload.get("tattoo_targets", []) or []); requested = bool(payload.get("tattoo_detail", False)) or bool(targets)
    if not requested: return result
    status = tattoo_detail_status(); result["tattoo_detail_status"] = status
    threshold = float(payload.get("tattoo_similarity_threshold", 0.84)); retries = int(payload.get("tattoo_similarity_retries", 2))
    if not bool(payload.get("execute", False)):
        try: result["tattoo_detail_plan"] = build_tattoo_detail_plan(targets, str(payload.get("prompt", "")), similarity_threshold=threshold, max_similarity_retries=retries)
        except (TattooDetailError, TattooSimilarityError) as exc: return result | {"ok": False, "blocker": str(exc)}
        result["tattoo_detail_ready"] = bool(status["ready"]); return result
    if not status["ready"]:
        return result | {"ok": False, "generation_or_edit_completed": bool(result.get("ok") and result.get("images")), "blocker": "tattoo detail requested but v1 tattoo runtime is not ready: " + "; ".join(status.get("blockers", []))}
    if not result.get("ok"): return result
    images = list(result.get("images", []) or [])
    if not images: return result | {"ok": False, "blocker": "tattoo detail requested but image backend returned no images"}
    identity_refs, style_refs, _ = _edit_references(result)
    try:
        detailed = apply_tattoo_detailing(images[0], targets, original_prompt=str(payload.get("prompt", "")), negative_prompt=payload.get("negative_prompt"), seed=payload.get("seed"), identity_references=identity_refs, style_references=style_refs, similarity_threshold=threshold, max_similarity_retries=retries)
    except (TattooDetailError, TattooSimilarityError) as exc:
        return result | {"ok": False, "generation_or_edit_completed": True, "blocker": str(exc)}
    result["tattoo_detail"] = detailed; result["images"] = [detailed["image"]]
    result.setdefault("provenance", {}).update({"tattoo_detail_schema": detailed["schema"], "tattoo_detail_fingerprint_sha256": detailed["fingerprint_sha256"], "tattoo_detail_applied_targets": detailed["applied_targets"], "tattoo_detail_all_verified": detailed["all_verified"], "tattoo_detail_unverified_target_ids": detailed["unverified_target_ids"], "tattoo_detail_after_self_repair": bool(result.get("self_repair"))})
    return result


def main(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    direct = _direct_quality_action(payload)
    if direct is not None: return direct
    result = runner_main(payload)
    result = _apply_auto_repair(result, payload)
    result = _apply_tattoo_detail(result, payload)
    return result
