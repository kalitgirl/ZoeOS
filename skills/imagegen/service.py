"""Zoe ImageGen v0.9 service entrypoint.

Normal requests remain backward-compatible with runner.main. When auto_repair
is explicitly requested on an executed local generation/edit, the service
selects the best measurable candidate, runs the bounded semantic self-repair
loop, and returns the verified repaired image only when the loop accepts it.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .runner import main as runner_main
from .quality_intelligence import rank_candidate_images
from .semantic_detector import (
    SemanticDetectorConfig,
    SemanticDetectorError,
    detect_semantic_defects,
    semantic_detector_status,
)
from .self_repair import SelfRepairError, repair_image_closed_loop, self_repair_status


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


def _primary_edit_references(result: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    lock = result.get("reference_lock") or {}
    identity = (lock.get("identity") or {}).get("primary")
    style = (lock.get("style") or {}).get("primary")
    return identity, style


def _direct_quality_action(payload: dict[str, Any]) -> dict[str, Any] | None:
    action = str(payload.get("quality_action", "")).strip().lower()
    if not action:
        return None
    if action == "status":
        return {
            "ok": True,
            "semantic_detector": semantic_detector_status(),
            "self_repair": self_repair_status(),
        }
    if action == "semantic_detect":
        try:
            image = _local_image(str(payload.get("source_image", "")))
            config = SemanticDetectorConfig.from_env()
            report = detect_semantic_defects(image, config=config)
            return {"ok": True, "semantic_detection": report}
        except (ValueError, SemanticDetectorError) as exc:
            return {"ok": False, "blocker": str(exc)}
    if action == "self_repair":
        try:
            image = _local_image(str(payload.get("source_image", "")))
            repaired = repair_image_closed_loop(
                image,
                original_prompt=str(payload.get("prompt", "")),
                negative_prompt=payload.get("negative_prompt"),
                seed=payload.get("seed"),
                max_repairs=int(payload.get("auto_repair_max", 3)),
                candidates_per_repair=int(payload.get("auto_repair_candidates", 2)),
                minimum_utility_gain=float(payload.get("auto_repair_min_gain", 0.005)),
            )
            return {"ok": True, "images": [repaired["image"]], "self_repair": repaired}
        except (ValueError, SelfRepairError) as exc:
            return {"ok": False, "blocker": str(exc)}
    return {"ok": False, "blocker": f"unsupported quality_action: {action}"}


def main(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    direct = _direct_quality_action(payload)
    if direct is not None:
        return direct

    result = runner_main(payload)
    auto_repair = bool(payload.get("auto_repair", False))
    if not auto_repair:
        return result

    status = self_repair_status()
    result["self_repair_status"] = status
    if not status["ready"]:
        return result | {
            "ok": False,
            "generation_or_edit_completed": bool(result.get("ok") and result.get("images")),
            "blocker": "auto_repair requested but local self-repair runtime is not ready: " + "; ".join(status["blockers"]),
        }

    # Planning requests can report readiness without executing inference.
    if not bool(payload.get("execute", False)):
        result["auto_repair_ready"] = True
        return result
    if not result.get("ok"):
        return result
    images = list(result.get("images", []) or [])
    if not images:
        return result | {"ok": False, "blocker": "auto_repair requested but image backend returned no images"}

    try:
        ranking = rank_candidate_images(images)
        selected_index = int(ranking["selected_index"])
        selected = images[selected_index]
        identity_ref, style_ref = _primary_edit_references(result)
        repaired = repair_image_closed_loop(
            selected,
            original_prompt=str(payload.get("prompt", "")),
            negative_prompt=payload.get("negative_prompt"),
            seed=payload.get("seed"),
            max_repairs=int(payload.get("auto_repair_max", 3)),
            candidates_per_repair=int(payload.get("auto_repair_candidates", 2)),
            minimum_utility_gain=float(payload.get("auto_repair_min_gain", 0.005)),
            identity_reference=identity_ref,
            style_reference=style_ref,
        )
    except SelfRepairError as exc:
        return result | {
            "ok": False,
            "generation_or_edit_completed": True,
            "candidate_ranking": ranking if "ranking" in locals() else None,
            "blocker": str(exc),
        }

    result["candidate_ranking_before_self_repair"] = ranking
    result["self_repair"] = repaired
    result["images"] = [repaired["image"]]
    result.setdefault("provenance", {})
    result["provenance"].update(
        {
            "self_repair_schema": repaired["schema"],
            "self_repair_fingerprint_sha256": repaired["fingerprint_sha256"],
            "self_repair_attempted": repaired["attempted_repairs"],
            "self_repair_accepted": repaired["accepted_repairs"],
            "self_repair_kept_original": repaired["kept_original"],
        }
    )
    return result
