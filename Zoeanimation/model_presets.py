"""Offline model metadata and preparation plans for the animation sub-skill.

Loading a preset does not fetch weights, install dependencies, or execute a
backend. Recorded workflow settings still require validation on the host.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from .upstream import UPSTREAMS

MANIFEST_PATH = Path(__file__).resolve().parent / "config" / "model_presets.json"


@dataclass(frozen=True)
class ModelPreset:
    preset_id: str
    adapter_ids: tuple[str, ...]
    tasks: tuple[str, ...]
    source: dict
    base_model: str
    weights: tuple[dict, ...]
    inference: dict
    settings: dict

    @property
    def source_id(self) -> str:
        return self.source["id"]

    @property
    def source_url(self) -> str:
        return self.source["url"]


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _object(value: object, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object")
    return value


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value


def _strings(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{field} must be a nonempty list of strings")
    result = tuple(_string(item, field) for item in value)
    if len(set(result)) != len(result):
        raise ValueError(f"{field} must not contain duplicates")
    return result


def _positive_number(value: object, field: str) -> None:
    if type(value) not in (int, float) or not 0 < value < float("inf"):
        raise ValueError(f"{field} must be a positive finite number")


def _relative_path(value: object, field: str) -> str:
    filename = _string(value, field)
    path = Path(filename)
    if path.is_absolute() or ".." in path.parts or "\\" in filename or "\x00" in filename:
        raise ValueError(f"{field} must be a relative path")
    return filename


def load_model_presets(path: Path = MANIFEST_PATH) -> dict[str, ModelPreset]:
    """Load the local manifest, rejecting malformed or ambiguous metadata."""
    data = _object(
        json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_object),
        "Manifest",
    )
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Unsupported model preset schema")
    entries = _object(data.get("presets"), "presets")
    result: dict[str, ModelPreset] = {}
    source_ids: set[str] = set()
    for preset_id, entry in entries.items():
        _string(preset_id, "preset_id")
        spec = _object(entry, preset_id)
        adapters = _strings(spec.get("adapter_ids"), "adapter_ids")
        unknown_adapters = set(adapters).difference(UPSTREAMS)
        if unknown_adapters:
            raise ValueError(f"Unknown model preset adapter IDs: {', '.join(sorted(unknown_adapters))}")
        tasks = _strings(spec.get("tasks"), "tasks")
        if not set(tasks).issubset({"text_to_video", "image_to_video"}):
            raise ValueError("Unknown model preset task")
        source = _object(spec.get("source"), "source")
        source_id = _string(source.get("id"), "source.id")
        if source_id in source_ids or source_id in entries:
            raise ValueError("Model preset source IDs must be unique and unambiguous")
        source_ids.add(source_id)
        if source.get("kind") != "huggingface_bucket":
            raise ValueError("Unsupported model source kind")
        if (
            len(source_id.split("/")) != 2
            or any(part in ("", ".", "..") for part in source_id.split("/"))
            or any(char in "?#%\\" or char.isspace() or ord(char) < 32 or ord(char) == 127 for char in source_id)
        ):
            raise ValueError("source.id must identify an owner and bucket")
        source_url = f"https://huggingface.co/buckets/{source_id}"
        if source.get("url") != source_url:
            raise ValueError("source.url does not match its bucket ID")
        _string(source.get("declared_license"), "source.declared_license")
        _string(source.get("task_support"), "source.task_support")
        workflow = _object(source.get("workflow"), "source.workflow")
        workflow_path = _relative_path(workflow.get("path"), "source.workflow.path")
        if workflow.get("url") != f"{source_url}/resolve/{quote(workflow_path)}":
            raise ValueError("Workflow URL does not match its bucket path")
        if workflow.get("task") not in tasks:
            raise ValueError("Workflow task must be supported by the preset")
        base_model = _string(spec.get("base_model"), "base_model")
        settings = _object(spec.get("settings"), "settings")
        steps = settings.get("steps")
        if type(steps) is not int or steps <= 0:
            raise ValueError("settings.steps must be a positive integer")
        _positive_number(settings.get("cfg"), "settings.cfg")
        _string(settings.get("sampler"), "settings.sampler")
        _string(settings.get("scheduler"), "settings.scheduler")
        weights = spec.get("weights")
        if not isinstance(weights, list) or len(weights) != 2:
            raise ValueError("Paired stage LoRA presets require two weights")
        for weight, stage in zip(weights, ("high_noise", "low_noise")):
            weight = _object(weight, "weight")
            if weight.get("stage") != stage:
                raise ValueError("LoRA weights must be ordered high_noise, low_noise")
            filename = _relative_path(weight.get("filename"), "weight.filename")
            if "/" in filename or not filename.endswith(".safetensors"):
                raise ValueError("LoRA filenames must be safetensors basenames")
            if type(weight.get("size_bytes")) is not int or weight["size_bytes"] <= 0:
                raise ValueError("weight.size_bytes must be a positive integer")
            if weight.get("download_url") != f"{source_url}/resolve/{quote(filename)}":
                raise ValueError("LoRA URL does not match its bucket filename")
            if weight.get("hf_uri") != f"hf://buckets/{source_id}/{filename}":
                raise ValueError("LoRA URI does not match its bucket filename")
            _relative_path(weight.get("target_directory"), "weight.target_directory")
            _positive_number(weight.get("strength"), "weight.strength")
        if weights[0]["filename"] == weights[1]["filename"]:
            raise ValueError("Paired LoRAs must have distinct filenames")
        inference = _object(spec.get("inference"), "inference")
        if inference.get("type") != "paired_stage_lora":
            raise ValueError("Unsupported model inference type")
        stages = inference.get("stages")
        if not isinstance(stages, list) or len(stages) != 2:
            raise ValueError("Inference requires high-noise and low-noise stages")
        next_step = 0
        for stage_spec, stage in zip(stages, ("high_noise", "low_noise")):
            stage_spec = _object(stage_spec, "inference.stage")
            if stage_spec.get("stage") != stage:
                raise ValueError("Inference stages must match the LoRA stages")
            start, end = stage_spec.get("start_step"), stage_spec.get("end_step")
            if type(start) is not int or type(end) is not int or start != next_step or not start < end <= steps:
                raise ValueError("Inference stage steps must be contiguous and within settings.steps")
            next_step = end
            for flag in ("add_noise", "return_with_leftover_noise"):
                if type(stage_spec.get(flag)) is not bool:
                    raise ValueError(f"inference.stage.{flag} must be a boolean")
        if next_step != steps:
            raise ValueError("Inference stages must cover all sampling steps")
        _strings(inference.get("external_requirements"), "inference.external_requirements")
        reference_models = _object(inference.get("reference_workflow_models"), "inference.reference_workflow_models")
        for component in ("high_noise", "low_noise", "text_encoder", "vae"):
            _relative_path(reference_models.get(component), f"reference_workflow_models.{component}")
        _string(inference.get("reference_workflow_note"), "inference.reference_workflow_note")
        result[preset_id] = ModelPreset(
            preset_id, adapters, tasks, source, base_model, tuple(weights), inference, settings,
        )
    return result


MODEL_PRESETS = load_model_presets()


def get_model_preset(preset_id: str) -> ModelPreset:
    """Resolve a key or bucket ID to a detached preset; unknown IDs fail."""
    if not isinstance(preset_id, str):
        raise ValueError("Model preset ID must be a string")
    if preset_id in MODEL_PRESETS:
        return copy.deepcopy(MODEL_PRESETS[preset_id])
    for preset in MODEL_PRESETS.values():
        if preset.source_id == preset_id:
            return copy.deepcopy(preset)
    raise ValueError(f"Unknown model preset: {preset_id}")


def prepare_model_plan(
    preset_id: str,
    task: str,
    adapter_id: str = "comfyui",
) -> dict:
    """Describe required setup and validation without changing host state."""
    preset = get_model_preset(preset_id)
    if task not in preset.tasks:
        raise ValueError(f"Unsupported task for {preset.preset_id}: {task}")
    if adapter_id not in preset.adapter_ids:
        raise ValueError(f"Unsupported adapter for {preset.preset_id}: {adapter_id}")
    inference = copy.deepcopy(preset.inference)
    requirements = list(inference["external_requirements"])
    requirements.insert(0, "Obtain both listed LoRA files and place them in the backend's LoRA directory.")
    if task == "text_to_video":
        inference["base_model_requirement"] = "Select and validate a Wan2.2 text-to-video-compatible high-noise and low-noise base model pair. The recorded base model and reference workflow are image-to-video examples."
        requirements.append("Provide and validate a text-to-video workflow; the supplied reference workflow uses an input image.")
    else:
        inference["base_model_requirement"] = preset.base_model
        requirements.append("Provide an input image and configure an image-to-video workflow.")
    return {
        "schema_version": 1,
        "parent_system": "ZoeOS",
        "component_type": "sub_skill",
        "preset_id": preset.preset_id,
        "adapter_id": adapter_id,
        "task": task,
        "status": "needs_setup",
        "generation_ready": False,
        "state_modified": False,
        "source": copy.deepcopy(preset.source),
        "base_model": preset.base_model if task == "image_to_video" else None,
        "reference_base_model": preset.base_model,
        "weights": copy.deepcopy(list(preset.weights)),
        "inference": inference,
        "settings": copy.deepcopy(preset.settings),
        "setup": {
            "status": "needs_setup",
            "requirements": requirements,
        },
        "validation": {
            "status": "needs_validation",
            "checks": [
                "Validate backend dependencies, GPU memory, precision, and required workflow nodes on the selected host.",
                "Validate task-specific base models, encoder/VAE pairing, and high/low LoRA stage routing.",
                "Verify the downloaded files against upstream provenance; the manifest records names and sizes, not cryptographic checksums.",
                "Run and assess a small task-specific generation before declaring the preset ready.",
            ],
        },
    }
