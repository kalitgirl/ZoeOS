"""Targeted tattoo-detail refinement for Zoe ImageGen v1.0.2.

Tattoo detailing is explicit and closed-loop. A tattoo target requires both a
local tattoo reference and a bounding box on the generated/edited subject. The
pass preserves identity/style references, uses the tattoo reference at full
strength, verifies the result against that reference, and retries bounded
micro-repairs when similarity remains below threshold.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any, Callable

from .tattoo_similarity import (
    DEFAULT_TATTOO_SIMILARITY_RETRIES,
    DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
    compare_tattoo_region,
    normalize_similarity_threshold,
    tattoo_retry_seed,
    tattoo_similarity_decision,
    tattoo_similarity_status,
)


class TattooDetailError(RuntimeError):
    pass


MAX_TATTOO_TARGETS = 8


def _local_file(source: str) -> str:
    raw = str(source or "").strip()
    if not raw:
        raise TattooDetailError("tattoo reference source must not be empty")
    if "://" in raw:
        raise TattooDetailError("tattoo detailing requires local tattoo reference files")
    path = Path(raw).expanduser().resolve()
    if not path.exists() or not path.is_file():
        raise TattooDetailError(f"tattoo reference file does not exist: {path}")
    return str(path)


def _bbox(value: Any) -> list[int]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise TattooDetailError("tattoo bbox must contain [left, top, right, bottom]")
    left, top, right, bottom = [int(v) for v in value]
    if right <= left or bottom <= top:
        raise TattooDetailError("tattoo bbox must have positive area")
    return [left, top, right, bottom]


def normalize_tattoo_targets(targets: list[dict[str, Any]] | tuple[dict[str, Any], ...]) -> list[dict[str, Any]]:
    items = list(targets or [])
    if not items:
        raise TattooDetailError("tattoo detailing requires at least one tattoo target")
    if len(items) > MAX_TATTOO_TARGETS:
        raise TattooDetailError(f"tattoo detailing supports at most {MAX_TATTOO_TARGETS} targets")
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        normalized.append({
            "target_id": str(item.get("target_id", f"tattoo-{index:03d}")),
            "reference_source": _local_file(str(item.get("reference_source", ""))),
            "bbox": _bbox(item.get("bbox")),
            "description": str(item.get("description", "tattoo")).strip() or "tattoo",
            "feather_radius": float(item.get("feather_radius", 4.0)),
            "dilate_radius": int(item.get("dilate_radius", 3)),
        })
    return normalized


def tattoo_detail_seed(seed: int | None, index: int) -> int | None:
    return None if seed is None else int(seed) + 2000 + int(index)


def tattoo_reference_entry(target: dict[str, Any], index: int) -> dict[str, Any]:
    return {
        "source": str(target["reference_source"]),
        "strength": 1.0,
        "fusion_weight": 1.0,
        "index": 10000 + int(index),
    }


def tattoo_editor_references(
    target: dict[str, Any],
    index: int,
    identity_references: list[dict[str, Any]] | None = None,
    style_references: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    identities = list(identity_references or [])
    styles = list(style_references or [])
    return identities, styles + [tattoo_reference_entry(target, index)]


def tattoo_detail_status(env: dict[str, str] | None = None) -> dict[str, Any]:
    try:
        from .v1_editor import V1EditorConfig
        config = V1EditorConfig.from_env(env)
        config.validate()
    except Exception as exc:
        return {"ready": False, "blockers": [str(exc)], "requires_local_reference_and_bbox": True}
    blockers: list[str] = []
    if not config.style_adapter_path:
        blockers.append("ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH is required for tattoo-reference conditioning")
    verifier = tattoo_similarity_status()
    blockers.extend(verifier.get("blockers", []))
    return {
        "ready": not blockers,
        "blockers": blockers,
        "requires_local_reference_and_bbox": True,
        "offline_by_default": bool(config.local_files_only),
        "preserves_identity_references": True,
        "similarity_verifier": verifier,
    }


def build_tattoo_detail_prompt(description: str, original_prompt: str = "") -> str:
    desc = str(description or "tattoo").strip() or "tattoo"
    prompt = (
        "Refine only the marked tattoo region so the tattoo matches the supplied tattoo reference as exactly as possible. "
        "Preserve its geometry, line paths, line weight, spacing, orientation, fill, shading, negative space, edge sharpness, scale and exact body placement. "
        "Do not invent extra tattoo marks. Do not remove reference marks. Preserve surrounding skin texture, anatomy, lighting and the rest of the image. "
        f"Tattoo target: {desc}."
    )
    source_context = str(original_prompt or "").strip()
    if source_context:
        prompt += f" Preserve the original scene intent: {source_context}"
    return prompt


def build_tattoo_retry_prompt(description: str, original_prompt: str, retry_index: int) -> str:
    return build_tattoo_detail_prompt(description, original_prompt) + (
        f" Verification retry {int(retry_index)}: the previous tattoo still differed from the reference. "
        "Prioritize exact line geometry, negative spaces, relative distances between marks and reference orientation over decorative interpretation."
    )


def build_tattoo_detail_plan(
    targets: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    original_prompt: str = "",
    *,
    similarity_threshold: float = DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
    max_similarity_retries: int = DEFAULT_TATTOO_SIMILARITY_RETRIES,
) -> dict[str, Any]:
    normalized = normalize_tattoo_targets(targets)
    threshold = normalize_similarity_threshold(similarity_threshold)
    retries = max(0, min(6, int(max_similarity_retries)))
    payload = {
        "schema": "zoeos.imagegen.tattoo-detail.v2",
        "targets": [dict(t) | {"detail_prompt": build_tattoo_detail_prompt(t["description"], original_prompt), "tattoo_reference_strength": 1.0} for t in normalized],
        "execution": "sequential_targeted_v1_inpaint_verify_retry",
        "identity_references_preserved": True,
        "tattoo_reference_role": "style",
        "verification": {
            "schema": "zoeos.imagegen.tattoo-similarity.v1",
            "threshold": threshold,
            "max_retries": retries,
            "fail_closed_exactness_claim": True,
        },
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def _mask_for_bbox(image: Any, bbox: list[int]):
    from PIL import Image, ImageDraw  # type: ignore
    width, height = image.size
    left, top, right, bottom = bbox
    left = max(0, min(width - 1, left)); top = max(0, min(height - 1, top))
    right = max(left + 1, min(width, right)); bottom = max(top + 1, min(height, bottom))
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rectangle([left, top, right - 1, bottom - 1], fill=255)
    return mask, {"left": left, "top": top, "right": right, "bottom": bottom}


def apply_tattoo_detailing(
    image: Any,
    tattoo_targets: list[dict[str, Any]] | tuple[dict[str, Any], ...],
    *,
    original_prompt: str = "",
    negative_prompt: str | None = None,
    seed: int | None = None,
    identity_references: list[dict[str, Any]] | None = None,
    style_references: list[dict[str, Any]] | None = None,
    editor_fn: Callable[..., dict[str, Any]] | None = None,
    editor_config: Any | None = None,
    verifier_fn: Callable[[Any, str, list[int]], dict[str, Any]] | None = None,
    similarity_threshold: float = DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
    max_similarity_retries: int = DEFAULT_TATTOO_SIMILARITY_RETRIES,
) -> dict[str, Any]:
    try:
        current = image.convert("RGB")
    except Exception as exc:
        raise TattooDetailError(f"tattoo detailing requires a Pillow-compatible image: {exc}") from exc
    targets = normalize_tattoo_targets(tattoo_targets)
    threshold = normalize_similarity_threshold(similarity_threshold)
    retries = max(0, min(6, int(max_similarity_retries)))
    if editor_fn is None:
        from .v1_editor import inpaint_with_references as editor_fn
    verifier_fn = verifier_fn or compare_tattoo_region
    base_identities = list(identity_references or [])
    base_styles = list(style_references or [])
    events: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="zoe-imagegen-tattoo-") as tmp:
        root = Path(tmp)
        for index, target in enumerate(targets):
            identities, styles = tattoo_editor_references(target, index, base_identities, base_styles)
            verification_history: list[dict[str, Any]] = []
            attempt = 0
            geometry = None
            while True:
                mask, geometry = _mask_for_bbox(current, target["bbox"])
                source_path = root / f"source-{index:02d}-attempt-{attempt:02d}.png"
                mask_path = root / f"mask-{index:02d}-attempt-{attempt:02d}.png"
                current.save(source_path, format="PNG"); mask.save(mask_path, format="PNG")
                task_seed = tattoo_detail_seed(seed, index) if attempt == 0 else tattoo_retry_seed(seed, index, attempt)
                prompt = build_tattoo_detail_prompt(target["description"], original_prompt) if attempt == 0 else build_tattoo_retry_prompt(target["description"], original_prompt, attempt)
                try:
                    edited = editor_fn(
                        prompt,
                        source_image=str(source_path),
                        mask_image=str(mask_path),
                        identity_references=identities,
                        style_references=styles,
                        composition_reference=None,
                        negative_prompt=negative_prompt,
                        seed=task_seed,
                        count=1,
                        feather_radius=max(1.0, float(target["feather_radius"])),
                        dilate_radius=max(1, int(target["dilate_radius"])),
                        config=editor_config,
                    )
                except Exception as exc:
                    raise TattooDetailError(f"tattoo detail pass failed for {target['target_id']}: {exc}") from exc
                images = list(edited.get("images", []) or [])
                if not images:
                    raise TattooDetailError("tattoo detail editor returned no images")
                candidate = images[0].convert("RGB")
                try:
                    report = verifier_fn(candidate, target["reference_source"], target["bbox"])
                except Exception as exc:
                    raise TattooDetailError(f"tattoo similarity verification failed for {target['target_id']}: {exc}") from exc
                decision = tattoo_similarity_decision(report.get("score", 0.0), threshold=threshold, attempt=attempt, max_retries=retries)
                verification_history.append({"attempt": attempt, "seed": task_seed, "report": report, "decision": decision})
                current = candidate
                if decision["verified"] or not decision["should_retry"]:
                    break
                attempt += 1

            final = verification_history[-1]
            events.append({
                "target_id": target["target_id"],
                "reference_source": target["reference_source"],
                "bbox": geometry,
                "attempts": len(verification_history),
                "identity_reference_count": len(identities),
                "base_style_reference_count": len(base_styles),
                "tattoo_reference_strength": 1.0,
                "verified": bool(final["decision"]["verified"]),
                "final_similarity_score": float(final["decision"]["score"]),
                "similarity_threshold": threshold,
                "verification_history": verification_history,
            })

    payload = {
        "schema": "zoeos.imagegen.tattoo-detail.v2",
        "ok": True,
        "image": current,
        "applied_targets": len(events),
        "all_verified": all(event["verified"] for event in events),
        "unverified_target_ids": [event["target_id"] for event in events if not event["verified"]],
        "events": events,
    }
    fingerprintable = dict(payload); fingerprintable.pop("image", None)
    canonical = json.dumps(fingerprintable, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
