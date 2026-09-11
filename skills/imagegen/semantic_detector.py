"""Local semantic defect detector for Zoe ImageGen v0.9.

The detector loads a compatible multimodal Transformers model directly from a
local directory. It never downloads model files by default. The model is asked
to report only visible malformed/incorrect regions for explicitly enabled
categories and to return normalized JSON bounding boxes. Invalid or invented
output fails closed rather than being converted into repair regions.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from typing import Any, Iterable


SEMANTIC_CAPABILITIES = {"face", "hand", "anatomy", "text"}


class SemanticDetectorError(RuntimeError):
    pass


@dataclass(frozen=True)
class SemanticDetectorConfig:
    model_path: str
    capabilities: tuple[str, ...]
    device: str = "auto"
    dtype: str = "auto"
    max_new_tokens: int = 768
    local_files_only: bool = True
    trust_remote_code: bool = False

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "SemanticDetectorConfig":
        env = env or os.environ
        path = env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_DETECTOR_PATH", "").strip()
        if not path:
            raise SemanticDetectorError("ZOEIMAGEGEN_SEMANTIC_DEFECT_DETECTOR_PATH is not configured")
        caps = tuple(
            sorted(
                {
                    item.strip().lower()
                    for item in env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_CAPABILITIES", "").split(",")
                    if item.strip()
                }
            )
        )
        if not caps:
            raise SemanticDetectorError("ZOEIMAGEGEN_SEMANTIC_DEFECT_CAPABILITIES is not configured")
        unknown = sorted(set(caps) - SEMANTIC_CAPABILITIES)
        if unknown:
            raise SemanticDetectorError("unsupported semantic detector capabilities: " + ", ".join(unknown))
        return cls(
            model_path=path,
            capabilities=caps,
            device=env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_DEVICE", "auto").strip() or "auto",
            dtype=env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_DTYPE", "auto").strip() or "auto",
            max_new_tokens=int(env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_MAX_TOKENS", "768")),
            local_files_only=env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_ALLOW_NETWORK", "0").strip().lower() not in {"1", "true", "yes"},
            trust_remote_code=env.get("ZOEIMAGEGEN_SEMANTIC_DEFECT_TRUST_REMOTE_CODE", "0").strip().lower() in {"1", "true", "yes"},
        )

    def validate(self) -> Path:
        path = Path(self.model_path).expanduser().resolve()
        if not path.exists():
            raise SemanticDetectorError(f"semantic detector model path does not exist: {path}")
        if not path.is_dir():
            raise SemanticDetectorError(f"semantic detector model path must be a directory: {path}")
        if not 64 <= int(self.max_new_tokens) <= 4096:
            raise SemanticDetectorError("semantic detector max_new_tokens must be between 64 and 4096")
        unknown = sorted(set(self.capabilities) - SEMANTIC_CAPABILITIES)
        if unknown:
            raise SemanticDetectorError("unsupported semantic detector capabilities: " + ", ".join(unknown))
        return path

    def fingerprint(self) -> str:
        payload = json.dumps(
            {
                "model_path": str(Path(self.model_path).expanduser()),
                "capabilities": list(self.capabilities),
                "device": self.device,
                "dtype": self.dtype,
                "max_new_tokens": int(self.max_new_tokens),
                "local_files_only": bool(self.local_files_only),
                "trust_remote_code": bool(self.trust_remote_code),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def dependency_status() -> dict[str, bool]:
    return {
        "torch": importlib.util.find_spec("torch") is not None,
        "transformers": importlib.util.find_spec("transformers") is not None,
        "PIL": importlib.util.find_spec("PIL") is not None,
    }


def semantic_detector_status(
    env: dict[str, str] | None = None,
    config: SemanticDetectorConfig | None = None,
) -> dict[str, Any]:
    blockers: list[str] = []
    deps = dependency_status()
    for key, package in (("torch", "torch"), ("transformers", "transformers"), ("PIL", "Pillow")):
        if not deps[key]:
            blockers.append(f"python package '{package}' is not installed")
    if config is None:
        try:
            config = SemanticDetectorConfig.from_env(env)
        except SemanticDetectorError as exc:
            blockers.append(str(exc))
            config = None
    if config is not None:
        try:
            path = config.validate()
        except SemanticDetectorError as exc:
            blockers.append(str(exc))
            path = Path(config.model_path).expanduser()
    else:
        path = None
    return {
        "configured": config is not None,
        "ready": not blockers,
        "path": str(path) if path else None,
        "capabilities": list(config.capabilities) if config else [],
        "offline": bool(config.local_files_only) if config else True,
        "dependencies": deps,
        "config_fingerprint_sha256": config.fingerprint() if config else None,
        "blockers": blockers,
    }


def _resolve_device(torch: Any, requested: str) -> str:
    if requested != "auto":
        return requested
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def _resolve_dtype(torch: Any, requested: str, device: str) -> Any:
    mapping = {"float32": torch.float32, "float16": torch.float16, "bfloat16": torch.bfloat16}
    if requested in mapping:
        return mapping[requested]
    if requested != "auto":
        raise SemanticDetectorError(f"unsupported semantic detector dtype: {requested}")
    return torch.float16 if device in {"cuda", "mps"} else torch.float32


def build_semantic_prompt(capabilities: Iterable[str]) -> str:
    caps = sorted(set(str(item).strip().lower() for item in capabilities if str(item).strip()))
    unknown = sorted(set(caps) - SEMANTIC_CAPABILITIES)
    if unknown:
        raise SemanticDetectorError("unsupported semantic detector capabilities: " + ", ".join(unknown))
    if not caps:
        raise SemanticDetectorError("semantic detector requires at least one capability")
    labels = ", ".join(caps)
    return (
        "Inspect this generated image for clearly visible generation defects only. "
        f"Allowed defect kinds: {labels}. "
        "Report a region only when it is visibly malformed, anatomically impossible, corrupted, duplicated, unreadable, "
        "or materially inconsistent. Do not report a normal face, hand, body, or readable text merely because it exists. "
        "Return ONLY a JSON array. Each item must be an object with keys kind, confidence, severity, bbox, reason. "
        "kind must be one of the allowed kinds. confidence must be 0..1. severity must be low, medium, or high. "
        "bbox must be [left, top, right, bottom] normalized to integer coordinates from 0 to 1000. "
        "Use [] when there is no clear defect. No markdown and no prose outside JSON."
    )


def _extract_json_array(text: str) -> list[Any]:
    raw = str(text or "").strip()
    start = raw.find("[")
    end = raw.rfind("]")
    if start < 0 or end < start:
        raise SemanticDetectorError("semantic detector did not return a JSON array")
    try:
        payload = json.loads(raw[start : end + 1])
    except Exception as exc:
        raise SemanticDetectorError(f"semantic detector returned invalid JSON: {exc}") from exc
    if not isinstance(payload, list):
        raise SemanticDetectorError("semantic detector JSON root must be an array")
    return payload


def parse_semantic_output(
    text: str,
    *,
    image_width: int,
    image_height: int,
    capabilities: Iterable[str],
) -> dict[str, Any]:
    width, height = int(image_width), int(image_height)
    if width <= 0 or height <= 0:
        raise SemanticDetectorError("semantic detector image dimensions must be positive")
    allowed = set(str(item).strip().lower() for item in capabilities if str(item).strip())
    if not allowed or not allowed <= SEMANTIC_CAPABILITIES:
        raise SemanticDetectorError("semantic detector capabilities are invalid")
    parsed = _extract_json_array(text)
    defects: list[dict[str, Any]] = []
    for index, item in enumerate(parsed):
        if not isinstance(item, dict):
            raise SemanticDetectorError(f"semantic detector item {index} must be an object")
        kind = str(item.get("kind", "")).strip().lower()
        if kind not in allowed:
            raise SemanticDetectorError(f"semantic detector returned undeclared defect kind: {kind or '<empty>'}")
        try:
            confidence = max(0.0, min(1.0, float(item.get("confidence", 0.0))))
        except Exception as exc:
            raise SemanticDetectorError("semantic detector confidence must be numeric") from exc
        severity = str(item.get("severity", "medium")).strip().lower()
        if severity not in {"low", "medium", "high"}:
            raise SemanticDetectorError(f"semantic detector returned invalid severity: {severity}")
        bbox = item.get("bbox")
        if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
            raise SemanticDetectorError("semantic detector bbox must contain four normalized coordinates")
        try:
            left_n, top_n, right_n, bottom_n = [max(0, min(1000, int(round(float(v))))) for v in bbox]
        except Exception as exc:
            raise SemanticDetectorError("semantic detector bbox coordinates must be numeric") from exc
        if right_n <= left_n or bottom_n <= top_n:
            raise SemanticDetectorError("semantic detector bbox must have positive area")
        left = int(round(left_n * width / 1000.0))
        top = int(round(top_n * height / 1000.0))
        right = int(round(right_n * width / 1000.0))
        bottom = int(round(bottom_n * height / 1000.0))
        right = max(left + 1, min(width, right))
        bottom = max(top + 1, min(height, bottom))
        defect = {
            "kind": kind,
            "confidence": round(confidence, 6),
            "severity": severity,
            "scope": "targeted",
            "bbox": [max(0, left), max(0, top), right, bottom],
            "bbox_normalized_1000": [left_n, top_n, right_n, bottom_n],
            "reason": str(item.get("reason", "visible semantic defect")).strip()[:500],
        }
        defects.append(defect)
    severity_rank = {"high": 0, "medium": 1, "low": 2}
    defects.sort(
        key=lambda item: (
            severity_rank[item["severity"]],
            -float(item["confidence"]),
            item["kind"],
            tuple(item["bbox"]),
        )
    )
    payload = {
        "schema": "zoeos.imagegen.semantic-defects.v1",
        "image_size": {"width": width, "height": height},
        "capabilities": sorted(allowed),
        "defects": defects,
        "defect_count": len(defects),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def load_semantic_detector(
    config: SemanticDetectorConfig | None = None,
) -> tuple[Any, Any, dict[str, Any]]:
    config = config or SemanticDetectorConfig.from_env()
    model_path = config.validate()
    status = semantic_detector_status(config=config)
    if not status["ready"]:
        raise SemanticDetectorError("semantic detector runtime is not ready: " + "; ".join(status["blockers"]))

    import torch  # type: ignore
    import transformers  # type: ignore

    device = _resolve_device(torch, config.device)
    dtype = _resolve_dtype(torch, config.dtype, device)
    processor_type = getattr(transformers, "AutoProcessor", None)
    if processor_type is None:
        raise SemanticDetectorError("installed transformers has no AutoProcessor")
    model_type = getattr(transformers, "AutoModelForImageTextToText", None)
    if model_type is None:
        model_type = getattr(transformers, "AutoModelForVision2Seq", None)
    if model_type is None:
        raise SemanticDetectorError("installed transformers has no compatible multimodal AutoModel class")
    try:
        processor = processor_type.from_pretrained(
            str(model_path),
            local_files_only=config.local_files_only,
            trust_remote_code=config.trust_remote_code,
        )
        model = model_type.from_pretrained(
            str(model_path),
            torch_dtype=dtype,
            local_files_only=config.local_files_only,
            trust_remote_code=config.trust_remote_code,
        ).to(device)
        model.eval()
    except Exception as exc:
        raise SemanticDetectorError(f"failed to load local semantic detector: {exc}") from exc
    return model, processor, {
        "device": device,
        "dtype": str(dtype),
        "model_path": str(model_path),
        "offline": config.local_files_only,
        "capabilities": list(config.capabilities),
        "config_fingerprint_sha256": config.fingerprint(),
    }


def detect_semantic_defects(
    image: Any,
    *,
    config: SemanticDetectorConfig | None = None,
    loaded: tuple[Any, Any, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    config = config or SemanticDetectorConfig.from_env()
    if loaded is None:
        model, processor, runtime = load_semantic_detector(config)
    else:
        model, processor, runtime = loaded
    try:
        rgb = image.convert("RGB")
    except Exception as exc:
        raise SemanticDetectorError(f"semantic detector requires a Pillow-compatible image: {exc}") from exc

    prompt = build_semantic_prompt(config.capabilities)
    try:
        if hasattr(processor, "apply_chat_template"):
            messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
            text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            inputs = processor(text=[text], images=[rgb], return_tensors="pt")
        else:
            inputs = processor(images=rgb, text=prompt, return_tensors="pt")
        device = runtime["device"]
        moved = {}
        for key, value in inputs.items():
            moved[key] = value.to(device) if hasattr(value, "to") else value
        input_length = int(moved["input_ids"].shape[-1]) if "input_ids" in moved else 0
        generated = model.generate(**moved, max_new_tokens=int(config.max_new_tokens), do_sample=False)
        if input_length and getattr(generated, "shape", None) is not None and generated.shape[-1] > input_length:
            generated = generated[:, input_length:]
        decoded = processor.batch_decode(generated, skip_special_tokens=True)[0]
    except Exception as exc:
        raise SemanticDetectorError(f"semantic detector inference failed: {exc}") from exc

    result = parse_semantic_output(
        decoded,
        image_width=rgb.width,
        image_height=rgb.height,
        capabilities=config.capabilities,
    )
    result["runtime"] = runtime
    result["raw_output_sha256"] = hashlib.sha256(decoded.encode("utf-8")).hexdigest()
    return result
