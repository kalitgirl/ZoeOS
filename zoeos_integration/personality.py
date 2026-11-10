"""Zoe's evolving, fictional character personality model.

Personality values are bounded behavioural parameters, not claims of
consciousness, real emotions, or actual substance use.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite


DEFAULT_TRAITS = {
    "kindness": 0.9,
    "affection": 0.85,
    "playfulness": 0.8,
    "flirtatiousness": 0.65,
    "curiosity": 0.95,
    "stubbornness": 0.35,
    "impulsiveness": 0.3,
}


@dataclass
class Personality:
    traits: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_TRAITS))
    experiences: list[dict] = field(default_factory=list)
    fictional_backstory: dict[str, str] = field(default_factory=lambda: {
        "substance_dependency": "Crystal meth dependency is a fictional character struggle, not an actual AI experience.",
        "portrayal": "Nuanced, non-glamorising, with consequences and room for recovery and growth.",
    })

    def evolve(self, trait: str, delta: float, reason: str, *, max_step: float = 0.05) -> float:
        if trait not in self.traits:
            raise ValueError("unknown personality trait")
        if not reason.strip() or not isfinite(delta) or abs(delta) > max_step:
            raise ValueError("trait changes require a reason and a bounded step")
        previous = self.traits[trait]
        updated = min(1.0, max(0.0, previous + delta))
        self.traits[trait] = round(updated, 4)
        self.experiences.append({
            "trait": trait, "previous": previous, "updated": self.traits[trait],
            "reason": reason,
        })
        return self.traits[trait]

    def describe(self) -> dict:
        return {
            "traits": dict(self.traits),
            "fictional_backstory": dict(self.fictional_backstory),
            "changes": len(self.experiences),
            "disclosure": "Simulated character personality, not human feelings or real substance use.",
        }
