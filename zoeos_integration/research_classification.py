"""Conservative, deterministic research finding classification.

A finding is classified only when a configured capability keyword matches.
Ambiguous matches remain unclassified for review instead of being guessed.
"""
from __future__ import annotations

from dataclasses import replace
from zoeos_integration.evolution_research import Finding

CAPABILITY_TERMS = {
    "voice": ("speech synthesis", "text to speech", "voice conversion", "speaker diarization"),
    "vision": ("image understanding", "visual grounding", "object detection"),
    "coding": ("code generation", "software engineering", "program synthesis"),
    "memory": ("long term memory", "retrieval augmented generation", "memory retrieval"),
    "gui": ("computer use", "gui agent", "screen interaction"),
    "animation": ("character animation", "motion synthesis", "lip sync"),
    "reasoning": ("reasoning benchmark", "chain of thought", "mathematical reasoning"),
}


def classify_finding(item: dict) -> dict:
    result = dict(item)
    text = " ".join(str(item.get(field, "")) for field in ("title", "summary")).lower()
    matched = [
        capability for capability, terms in CAPABILITY_TERMS.items()
        if any(term in text for term in terms)
    ]
    result["capability"] = matched[0] if len(matched) == 1 else "unclassified"
    return result


def classify_findings(items: list[dict]) -> list[dict]:
    return [classify_finding(item) for item in items]
