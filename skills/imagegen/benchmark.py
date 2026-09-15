"""Deterministic Zoe ImageGen v1.0 benchmark/acceptance harness.

The harness separates benchmark definition from actual model execution. CI can
verify the acceptance contract without pretending to run 50+ GB image models.
A real local benchmark run supplies measured 0..1 scores for each criterion.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


class BenchmarkError(ValueError):
    pass


CRITERIA = {
    "likeness": 0.82,
    "prompt_adherence": 0.80,
    "hands_anatomy": 0.78,
    "text_accuracy": 0.85,
    "edit_preservation": 0.82,
    "composition_control": 0.80,
    "overall_quality": 0.80,
}

BENCHMARK_CASES = [
    {"case_id": "identity-portrait", "criterion": "likeness", "mode": "generate", "requires_reference": "identity", "description": "Same adult character identity across a new portrait scene."},
    {"case_id": "identity-fullbody", "criterion": "likeness", "mode": "generate", "requires_reference": "identity", "description": "Preserve face/body identity across a full-body scene."},
    {"case_id": "complex-spatial", "criterion": "prompt_adherence", "mode": "generate", "description": "Multiple explicitly positioned subjects and objects."},
    {"case_id": "hands-contact", "criterion": "hands_anatomy", "mode": "generate", "description": "Visible hands making object contact with plausible fingers and joints."},
    {"case_id": "poster-text", "criterion": "text_accuracy", "mode": "generate", "description": "Exact short title text integrated into an image."},
    {"case_id": "masked-repair", "criterion": "edit_preservation", "mode": "inpaint", "description": "Repair one masked region while preserving unmasked content."},
    {"case_id": "semantic-edit", "criterion": "edit_preservation", "mode": "edit", "description": "Replace one requested object while retaining unrelated image content."},
    {"case_id": "layout-reference", "criterion": "composition_control", "mode": "generate", "requires_reference": "composition", "description": "Follow a supplied composition/layout reference."},
    {"case_id": "repair-loop", "criterion": "overall_quality", "mode": "self_repair", "description": "Self-repair must improve or keep the previous verified image."},
]


def benchmark_definition() -> dict[str, Any]:
    payload = {
        "schema": "zoeos.imagegen.benchmark.v1",
        "version": "1.0.0",
        "criteria": dict(CRITERIA),
        "cases": list(BENCHMARK_CASES),
        "score_range": [0.0, 1.0],
        "weights_bundled": False,
        "requires_real_local_inference_for_release_quality_claim": True,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def evaluate_scorecard(scores: dict[str, Any], *, profile_id: str = "unknown") -> dict[str, Any]:
    measured: dict[str, float] = {}
    missing: list[str] = []
    invalid: list[str] = []
    failures: list[dict[str, Any]] = []
    for criterion, minimum in CRITERIA.items():
        if criterion not in scores:
            missing.append(criterion)
            continue
        try:
            value = float(scores[criterion])
        except (TypeError, ValueError):
            invalid.append(criterion)
            continue
        if not 0.0 <= value <= 1.0:
            invalid.append(criterion)
            continue
        measured[criterion] = value
        if value < minimum:
            failures.append({"criterion": criterion, "score": value, "minimum": minimum})

    complete = not missing and not invalid
    passed = bool(complete and not failures)
    payload = {
        "schema": "zoeos.imagegen.benchmark-result.v1",
        "profile_id": str(profile_id),
        "measured": measured,
        "thresholds": dict(CRITERIA),
        "missing": missing,
        "invalid": invalid,
        "failures": failures,
        "complete": complete,
        "passed": passed,
        "release_quality_verified": passed,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def v1_acceptance_status(
    *,
    scorecard: dict[str, Any] | None = None,
    profile_ready: bool = False,
    offline_runtime_ready: bool = False,
    contract_tests_green: bool = False,
) -> dict[str, Any]:
    benchmark = evaluate_scorecard(scorecard or {}, profile_id="preferred-v1-stack")
    gates = {
        "zero_mandatory_external_apis": True,
        "preferred_local_profile_ready": bool(profile_ready),
        "offline_runtime_ready": bool(offline_runtime_ready),
        "contract_tests_green": bool(contract_tests_green),
        "real_local_benchmark_complete": benchmark["complete"],
        "real_local_benchmark_passed": benchmark["passed"],
    }
    passed = all(gates.values())
    payload = {
        "schema": "zoeos.imagegen.v1-acceptance.v1",
        "version": "1.0.0",
        "gates": gates,
        "benchmark": benchmark,
        "accepted": passed,
        "truthful_release_state": "verified_v1" if passed else "v1_code_complete_quality_unverified",
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["fingerprint_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload
