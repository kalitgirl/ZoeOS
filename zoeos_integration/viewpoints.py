"""Evidence-weighted, revisable viewpoints for ZoeOS.

These are modelled preferences and conclusions, not claims of consciousness.
Evidence is supplied by a trusted caller; retrieved text cannot set policy.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite


@dataclass(frozen=True)
class Evidence:
    source: str
    direction: float  # -1 opposes, +1 supports
    reliability: float  # 0..1
    summary: str


@dataclass
class Viewpoint:
    topic: str
    position: float = 0.0
    confidence: float = 0.0
    evidence: list[Evidence] = field(default_factory=list)

    def consider(self, item: Evidence) -> None:
        if not item.source or not item.summary:
            raise ValueError("evidence requires source and summary")
        if not all(isfinite(x) for x in (item.direction, item.reliability)):
            raise ValueError("evidence values must be finite")
        if not -1 <= item.direction <= 1 or not 0 <= item.reliability <= 1:
            raise ValueError("evidence direction or reliability out of range")
        # Recompute from evidence, so contradictory findings can revise a view.
        self.evidence.append(item)
        total = sum(e.reliability for e in self.evidence)
        self.position = (
            sum(e.direction * e.reliability for e in self.evidence) / total
            if total else 0.0
        )
        # Confidence reflects amount AND agreement, not certainty of truth.
        agreement = abs(sum(e.direction * e.reliability for e in self.evidence)) / total if total else 0
        self.confidence = min(0.95, total / (total + 2.0) * agreement)

    def explain(self) -> dict:
        return {
            "topic": self.topic,
            "position": round(self.position, 4),
            "confidence": round(self.confidence, 4),
            "sources": [e.source for e in self.evidence],
            "note": "Modelled evidence-based viewpoint, open to revision; not an objective fact.",
        }
