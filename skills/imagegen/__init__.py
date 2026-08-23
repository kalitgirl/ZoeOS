"""Zoe ImageGen local-first image generation subsystem."""

from .runner import ImageRequest, ReferenceImage, execute_request, plan_request, request_fingerprint
from .local_backend import LocalBackendError, LocalModelConfig, runtime_status
from .quality_intelligence import (
    QualityIntelligenceError,
    QualityMetrics,
    build_targeted_repair_plan,
    evaluate_reference_files,
    rank_candidate_images,
    score_quality_metrics,
)
from .semantic_detector import (
    SemanticDetectorConfig,
    SemanticDetectorError,
    build_semantic_prompt,
    detect_semantic_defects,
    parse_semantic_output,
    semantic_detector_status,
)
from .self_repair import (
    SelfRepairError,
    compare_repair_candidate,
    repair_image_closed_loop,
    repair_utility,
    self_repair_status,
)

__all__ = [
    "ImageRequest",
    "ReferenceImage",
    "execute_request",
    "plan_request",
    "request_fingerprint",
    "LocalBackendError",
    "LocalModelConfig",
    "runtime_status",
    "QualityIntelligenceError",
    "QualityMetrics",
    "build_targeted_repair_plan",
    "evaluate_reference_files",
    "rank_candidate_images",
    "score_quality_metrics",
    "SemanticDetectorConfig",
    "SemanticDetectorError",
    "build_semantic_prompt",
    "detect_semantic_defects",
    "parse_semantic_output",
    "semantic_detector_status",
    "SelfRepairError",
    "compare_repair_candidate",
    "repair_image_closed_loop",
    "repair_utility",
    "self_repair_status",
]
