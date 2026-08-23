"""Zoe ImageGen request planner and local-first execution router.

v0.6 adds a local Precision Editor for masked inpainting and deterministic
outpainting while preserving the v0.5 identity/style/composition generation
paths and truthful capability negotiation.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from typing import Any, Iterable

MODES = {"generate", "edit", "variation", "inpaint", "outpaint"}
REFERENCE_ROLES = {"identity", "subject", "style", "composition", "content"}
OUTPUT_FORMATS = {"png", "jpeg", "webp"}
QUALITY_LEVELS = {"draft", "standard", "high", "ultra"}

BASE_PROVIDER_CAPABILITIES: dict[str, set[str]] = {
    "local": {"generate", "seed", "negative_prompt", "multiple_images"},
    "openai": {
        "generate", "edit", "variation", "reference", "identity_reference",
        "transparent_background", "high_fidelity_input", "multiple_images",
    },
}


class ImageGenRequestError(ValueError):
    pass


class NoCompatibleProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class ReferenceImage:
    source: str
    role: str = "content"
    strength: float = 1.0

    def normalized(self) -> dict[str, Any]:
        source = self.source.strip()
        role = self.role.strip().lower()
        strength = float(self.strength)
        if not source:
            raise ImageGenRequestError("reference source must not be empty")
        if role not in REFERENCE_ROLES:
            raise ImageGenRequestError(f"unsupported reference role: {role}")
        if not 0.0 <= strength <= 1.0:
            raise ImageGenRequestError("reference strength must be between 0 and 1")
        return {"source": source, "role": role, "strength": strength}


@dataclass(frozen=True)
class ImageRequest:
    prompt: str
    mode: str = "generate"
    width: int = 1024
    height: int = 1024
    count: int = 1
    quality: str = "standard"
    output_format: str = "png"
    transparent_background: bool = False
    negative_prompt: str | None = None
    seed: int | None = None
    source_image: str | None = None
    mask_image: str | None = None
    references: tuple[ReferenceImage, ...] = ()

    def normalized(self) -> dict[str, Any]:
        prompt = self.prompt.strip()
        mode = self.mode.strip().lower()
        quality = self.quality.strip().lower()
        output_format = self.output_format.strip().lower()
        if not prompt:
            raise ImageGenRequestError("prompt must not be empty")
        if mode not in MODES:
            raise ImageGenRequestError(f"unsupported mode: {mode}")
        if quality not in QUALITY_LEVELS:
            raise ImageGenRequestError(f"unsupported quality: {quality}")
        if output_format not in OUTPUT_FORMATS:
            raise ImageGenRequestError(f"unsupported output format: {output_format}")
        if not (256 <= int(self.width) <= 4096 and 256 <= int(self.height) <= 4096):
            raise ImageGenRequestError("width and height must be between 256 and 4096")
        if not 1 <= int(self.count) <= 8:
            raise ImageGenRequestError("count must be between 1 and 8")
        if self.seed is not None and int(self.seed) < 0:
            raise ImageGenRequestError("seed must be non-negative")
        source_image = self.source_image.strip() if self.source_image else None
        mask_image = self.mask_image.strip() if self.mask_image else None
        if mode in {"edit", "variation", "inpaint", "outpaint"} and not source_image:
            raise ImageGenRequestError(f"{mode} requires source_image")
        if mode == "inpaint" and not mask_image:
            raise ImageGenRequestError("inpaint requires mask_image")
        if mode == "outpaint" and mask_image:
            raise ImageGenRequestError("outpaint builds its mask automatically; mask_image must be omitted")
        if mask_image and not source_image:
            raise ImageGenRequestError("mask_image requires source_image")
        return {
            "prompt": prompt,
            "mode": mode,
            "width": int(self.width),
            "height": int(self.height),
            "count": int(self.count),
            "quality": quality,
            "output_format": output_format,
            "transparent_background": bool(self.transparent_background),
            "negative_prompt": self.negative_prompt.strip() if self.negative_prompt else None,
            "seed": int(self.seed) if self.seed is not None else None,
            "source_image": source_image,
            "mask_image": mask_image,
            "references": [ref.normalized() for ref in self.references],
        }


def canonical_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def request_fingerprint(request: ImageRequest) -> str:
    return hashlib.sha256(canonical_json(request.normalized()).encode("utf-8")).hexdigest()


def required_capabilities(request: ImageRequest) -> set[str]:
    data = request.normalized()
    required = {data["mode"]}
    if data["references"]:
        required.add("reference")
        roles = {item["role"] for item in data["references"]}
        if "identity" in roles:
            required.add("identity_reference")
        if "style" in roles:
            required.add("style_reference")
        if "composition" in roles:
            required.add("composition_reference")
        if data["mode"] != "generate":
            required.add("reference_editing")
    if data["transparent_background"]:
        required.add("transparent_background")
    if data["negative_prompt"]:
        required.add("negative_prompt")
    if data["seed"] is not None:
        required.add("seed")
    if data["count"] > 1:
        required.add("multiple_images")
    return required


def provider_capabilities(provider: str, env: dict[str, str] | None = None) -> set[str]:
    caps = set(BASE_PROVIDER_CAPABILITIES.get(provider, set()))
    env = env or os.environ
    if provider == "local":
        if env.get("ZOEIMAGEGEN_IP_ADAPTER_PATH", "").strip():
            caps.update({"reference", "identity_reference"})
        if env.get("ZOEIMAGEGEN_STYLE_ADAPTER_PATH", "").strip():
            caps.update({"reference", "style_reference"})
        if env.get("ZOEIMAGEGEN_CONTROLNET_PATH", "").strip() and env.get("ZOEIMAGEGEN_CONTROLNET_PIPELINE_CLASS", "").strip():
            caps.update({"reference", "composition_reference"})
        if env.get("ZOEIMAGEGEN_INPAINT_MODEL_PATH", "").strip():
            caps.update({"inpaint", "outpaint"})
    return caps


def configured_providers(env: dict[str, str] | None = None) -> list[str]:
    env = env or os.environ
    providers: list[str] = []
    if env.get("ZOEIMAGEGEN_MODEL_PATH", "").strip():
        providers.append("local")
    if env.get("OPENAI_API_KEY", "").strip():
        providers.append("openai")
    return providers


def choose_provider(
    request: ImageRequest,
    providers: Iterable[str] | None = None,
    env: dict[str, str] | None = None,
) -> str:
    candidates = list(providers if providers is not None else configured_providers(env))
    needed = required_capabilities(request)
    for provider in candidates:
        if needed <= provider_capabilities(provider, env):
            return provider
    raise NoCompatibleProviderError(
        "no configured image provider satisfies request capabilities: "
        + canonical_json({"required": sorted(needed), "configured": candidates})
    )


def plan_request(
    request: ImageRequest,
    providers: Iterable[str] | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    normalized = request.normalized()
    fingerprint = request_fingerprint(request)
    needed = sorted(required_capabilities(request))
    try:
        provider = choose_provider(request, providers, env)
        ready, blocker = True, None
    except NoCompatibleProviderError as exc:
        provider, ready, blocker = None, False, str(exc)
    return {
        "ok": ready,
        "provider": provider,
        "request": normalized,
        "required_capabilities": needed,
        "fingerprint_sha256": fingerprint,
        "provenance": {
            "schema": "zoeos.imagegen.request.v6",
            "fingerprint_sha256": fingerprint,
            "provider_selected": provider,
            "local_first": True,
        },
        "blocker": blocker,
    }


def _execute_generation(data: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    reference_plan = None
    identity_refs: list[dict[str, Any]] = []
    style_refs: list[dict[str, Any]] = []
    composition_ref: dict[str, Any] | None = None
    if data["references"]:
        from .reference_lock import ReferenceLockError, build_reference_lock_plan
        try:
            reference_plan = build_reference_lock_plan(data["references"])
        except ReferenceLockError as exc:
            return plan | {"ok": False, "blocker": str(exc)}
        unsupported = [role for role, refs in reference_plan["other_roles"].items() if refs]
        if unsupported:
            return plan | {
                "ok": False,
                "blocker": "local Reference Lock v0.6 does not execute roles: " + ", ".join(sorted(unsupported)),
            }
        identity_refs = reference_plan["identity"]["fusion_inputs"]
        style_refs = reference_plan["style"]["fusion_inputs"]
        composition_ref = reference_plan["composition"]["primary"]

    from .local_backend import LocalBackendError, generate_text_to_image
    try:
        result = generate_text_to_image(
            data["prompt"],
            width=data["width"],
            height=data["height"],
            negative_prompt=data["negative_prompt"],
            seed=data["seed"],
            count=data["count"],
            identity_references=identity_refs,
            style_references=style_refs,
            composition_reference=composition_ref,
        )
    except LocalBackendError as exc:
        return plan | {"ok": False, "blocker": str(exc)}
    result["request_fingerprint_sha256"] = plan["fingerprint_sha256"]
    result["reference_lock"] = reference_plan
    result["provenance"] = plan["provenance"] | {
        "backend": "local_diffusers",
        "network_required": False,
        "reference_lock_fingerprint_sha256": reference_plan.get("fingerprint_sha256") if reference_plan else None,
        "identity_reference_count": len(identity_refs),
        "style_reference_count": len(style_refs),
        "composition_reference_used": bool(composition_ref),
    }
    return result


def _execute_precision_edit(data: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    if data["references"]:
        return plan | {
            "ok": False,
            "blocker": "Precision Editor v0.6 does not yet combine reference conditioning with edits",
        }
    from .precision_editor import PrecisionEditError, build_precision_edit_plan
    try:
        edit_plan = build_precision_edit_plan(
            mode=data["mode"],
            source_image=data["source_image"],
            mask_image=data["mask_image"],
            target_width=data["width"],
            target_height=data["height"],
        )
    except PrecisionEditError as exc:
        return plan | {"ok": False, "blocker": str(exc)}

    from .local_backend import LocalBackendError, inpaint_image, outpaint_image
    try:
        if data["mode"] == "inpaint":
            result = inpaint_image(
                data["prompt"],
                source_image=data["source_image"],
                mask_image=data["mask_image"],
                negative_prompt=data["negative_prompt"],
                seed=data["seed"],
                count=data["count"],
            )
        else:
            result = outpaint_image(
                data["prompt"],
                source_image=data["source_image"],
                target_width=data["width"],
                target_height=data["height"],
                negative_prompt=data["negative_prompt"],
                seed=data["seed"],
                count=data["count"],
            )
    except LocalBackendError as exc:
        return plan | {"ok": False, "blocker": str(exc), "precision_edit": edit_plan}

    result["request_fingerprint_sha256"] = plan["fingerprint_sha256"]
    result["precision_edit"] = edit_plan
    result["provenance"] = plan["provenance"] | {
        "backend": "local_diffusers_inpaint",
        "network_required": False,
        "precision_edit_fingerprint_sha256": edit_plan["fingerprint_sha256"],
        "mask_semantics": edit_plan["mask_semantics"],
    }
    return result


def execute_request(request: ImageRequest, providers: Iterable[str] | None = None) -> dict[str, Any]:
    plan = plan_request(request, providers)
    if not plan["ok"]:
        return plan
    if plan["provider"] != "local":
        return plan | {
            "ok": False,
            "blocker": "hosted provider adapter is optional and not implemented in Zoe ImageGen v0.6",
        }

    data = request.normalized()
    if data["mode"] == "generate":
        return _execute_generation(data, plan)
    if data["mode"] in {"inpaint", "outpaint"}:
        return _execute_precision_edit(data, plan)
    return plan | {
        "ok": False,
        "blocker": f"v0.6 local backend does not yet execute {data['mode']} mode",
    }


def main(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    refs = tuple(
        ReferenceImage(
            str(item.get("source", "")),
            str(item.get("role", "content")),
            float(item.get("strength", 1.0)),
        )
        for item in payload.get("references", [])
    )
    request = ImageRequest(
        prompt=str(payload.get("prompt", "")),
        mode=str(payload.get("mode", "generate")),
        width=int(payload.get("width", 1024)),
        height=int(payload.get("height", 1024)),
        count=int(payload.get("count", 1)),
        quality=str(payload.get("quality", "standard")),
        output_format=str(payload.get("output_format", "png")),
        transparent_background=bool(payload.get("transparent_background", False)),
        negative_prompt=payload.get("negative_prompt"),
        seed=payload.get("seed"),
        source_image=payload.get("source_image"),
        mask_image=payload.get("mask_image"),
        references=refs,
    )
    return execute_request(request) if bool(payload.get("execute", False)) else plan_request(request)
