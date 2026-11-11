"""Zoe Animation Studio generator routing package."""

from Zoeanimation.model_presets import MODEL_PRESETS, ModelPreset, get_model_preset, prepare_model_plan

from .router import GenerationRequest, GeneratorRouter, HardwareProfile
from .upstream import UPSTREAMS, UpstreamSpec

__all__ = [
    "GenerationRequest",
    "GeneratorRouter",
    "HardwareProfile",
    "UPSTREAMS",
    "UpstreamSpec",
    "MODEL_PRESETS",
    "ModelPreset",
    "get_model_preset",
    "prepare_model_plan",
]
