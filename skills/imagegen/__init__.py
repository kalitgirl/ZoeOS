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
    semantic_detector_status,
)
from .semantic_detector import SemanticDetectorConfig, detect_semantic_defects
from .self_repair import repair_image_closed_loop
from .v1_editor import V1EditorConfig, inpaint_with_references, v1_editor_status
from .v1_self_repair import repair_image_closed_loop_v1
from .model_profiles import get_profile, list_profiles, preferred_stack_status, profile_status
from .benchmark import benchmark_definition, evaluate_scorecard, v1_acceptance_status
from .tattoo_detailing import (
    TattooDetailError,
    apply_tattoo_detailing,
    build_tattoo_detail_plan,
    build_tattoo_detail_prompt,
    build_tattoo_retry_prompt,
    normalize_tattoo_targets,
    tattoo_detail_seed,
    tattoo_detail_status,
    tattoo_editor_references,
    tattoo_reference_entry,
)
from .tattoo_similarity import (
    DEFAULT_TATTOO_SIMILARITY_RETRIES,
    DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
    TattooSimilarityError,
    compare_tattoo_region,
    normalize_similarity_threshold,
    tattoo_retry_seed,
    tattoo_similarity_decision,
    tattoo_similarity_status,
    verify_tattoo_targets,
)
from .tattoo_alignment import (
    DEFAULT_ALIGNMENT_MAX_CANDIDATES,
    TattooAlignmentError,
    align_reference_to_subject,
    alignment_search_contract,
    build_alignment_candidates,
    select_best_alignment_candidate,
    tattoo_alignment_status,
)

__all__ = [
    "ImageRequest", "ReferenceImage", "execute_request", "plan_request", "request_fingerprint",
    "LocalBackendError", "LocalModelConfig", "runtime_status",
    "QualityIntelligenceError", "QualityMetrics", "build_targeted_repair_plan",
    "evaluate_reference_files", "rank_candidate_images", "score_quality_metrics", "semantic_detector_status",
    "SemanticDetectorConfig", "detect_semantic_defects", "repair_image_closed_loop",
    "V1EditorConfig", "inpaint_with_references", "v1_editor_status", "repair_image_closed_loop_v1",
    "get_profile", "list_profiles", "preferred_stack_status", "profile_status",
    "benchmark_definition", "evaluate_scorecard", "v1_acceptance_status",
    "TattooDetailError", "apply_tattoo_detailing", "build_tattoo_detail_plan",
    "build_tattoo_detail_prompt", "build_tattoo_retry_prompt", "normalize_tattoo_targets", "tattoo_detail_seed",
    "tattoo_detail_status", "tattoo_editor_references", "tattoo_reference_entry",
    "DEFAULT_TATTOO_SIMILARITY_RETRIES", "DEFAULT_TATTOO_SIMILARITY_THRESHOLD",
    "TattooSimilarityError", "compare_tattoo_region", "normalize_similarity_threshold",
    "tattoo_retry_seed", "tattoo_similarity_decision", "tattoo_similarity_status", "verify_tattoo_targets",
    "DEFAULT_ALIGNMENT_MAX_CANDIDATES", "TattooAlignmentError", "align_reference_to_subject",
    "alignment_search_contract", "build_alignment_candidates", "select_best_alignment_candidate",
    "tattoo_alignment_status",
]
