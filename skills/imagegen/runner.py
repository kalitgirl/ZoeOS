"""Provider-agnostic image generation request planner for ZoeOS.

v0.1.0 intentionally performs no model inference. It validates and fingerprints
requests, then chooses a compatible configured provider. Provider adapters can
be added without changing the public request contract.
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

PROVIDER_CAPABILITIES: dict[str, set[str]] = {
    "openai": {
        "generate", "edit", "variation", "reference", "identity_reference",
        "transparent_background", "high_fidelity_input", "multiple_images",
    },
    "local": {
        "generate", "edit", "variation", "inpaint", "outpaint", "reference",
        "style_reference", "composition_reference", "seed", "negative_prompt",
        "transparent_background", "multiple_images",
    },
}


class ImageGenRequestError(ValueError):
    """Raised when an image request is malformed or internally contradictory."""


class NoCompatibleProviderError(RuntimeError):
    """Raised when no configured provider can satisfy all required capabilities."""


@dataclass(frozen=True)
class ReferenceImage:
    source: str
    role: str = "content"
    strength: float = 1.0

    def normalized(self) -> dict[str, Any]:
        source = self.source.strip()
        role = self.role.strip().lower()
        if not source:
            raise ImageGenRequestError("reference source must not be empty")
        if role not in REFERENCE_ROLES:
            raise ImageGenRequestError(f"unsupported reference role: {role}")
        strength = float(self.strength)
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
        if int(self.count) < 1 or int(self.count) > 8:
            raise ImageGenRequestError("count must be between 1 and 8")
        if self.seed is not None and int(self.seed) < 0:
            raise ImageGenRequestError("seed must be non-negative")

        source_image = self.source_image.strip() if self.source_image else None
        mask_image = self.mask_image.strip() if self.mask_image else None
        if mode in {"edit", "variation", "inpaint", "outpaint"} and not source_image:
            raise ImageGenRequestError(f"{mode} requires source_image")
        if mode == "inpaint" and not mask_image:
            raise ImageGenRequestError("inpaint requires mask_image")
        if mask_image and not source_image:
            raise ImageGenRequestError("mask_image requires source_image")

        refs = [ref.normalized() for ref in self.references]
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
            "references": refs,
        }


def canonical_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def request_fingerprint(request: ImageRequest) -> str:
    payload = canonical_json(request.normalized()).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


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
    if data["transparent_background"]:
        required.add("transparent_background")
    if data["negative_prompt"]:
        required.add("negative_prompt")
    if data["seed"] is not None:
        required.add("seed")
    if data["count"] > 1:
        required.add("multiple_images")
    return required


def configured_providers(env: dict[str, str] | None = None) -> list[str]:
    env = env or os.environ
    providers: list[str] = []
    if env.get("OPENAI_API_KEY", "").strip():
        providers.append("openai")
    if env.get("ZOEIMAGEGEN_LOCAL_URL", "").strip():
        providers.append("local")
    return providers


def choose_provider(request: ImageRequest, providers: Iterable[str] | None = None) -> str:
    candidates = list(providers if providers is not None else configured_providers())
    needed = required_capabilities(request)
    for provider in candidates:
        capabilities = PROVIDER_CAPABILITIES.get(provider, set())
        if needed <= capabilities:
            return provider
    detail = {"required": sorted(needed), "configured": candidates}
    raise NoCompatibleProviderError(
        "no configured image provider satisfies request capabilities: " + canonical_json(detail)
    )


def plan_request(request: ImageRequest, providers: Iterable[str] | None = None) -> dict[str, Any]:
    normalized = request.normalized()
    fingerprint = request_fingerprint(request)
    needed = sorted(required_capabilities(request))
    try:
        provider = choose_provider(request, providers)
        ready = True
        blocker = None
    except NoCompatibleProviderError as exc:
        provider = None
        ready = False
        blocker = str(exc)
    return {
        "ok": ready,
        "provider": provider,
        "request": normalized,
        "required_capabilities": needed,
        "fingerprint_sha256": fingerprint,
        "provenance": {
            "schema": "zoeos.imagegen.request.v1",
            "fingerprint_sha256": fingerprint,
            "provider_selected": provider,
        },
        "blocker": blocker,
    }


def main(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or {}
    refs = tuple(
        ReferenceImage(
            source=str(item.get("source", "")),
            role=str(item.get("role", "content")),
            strength=float(item.get("strength", 1.0)),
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
    return plan_request(request)
