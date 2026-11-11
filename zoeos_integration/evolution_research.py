"""Deterministic research-to-experiment planner for ZoeOS.

This module does not browse, execute code or deploy changes. Callers supply
source-backed findings and measured capability gaps; it creates an auditable
priority queue for an autonomous evolution loop.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Iterable
import json


@dataclass(frozen=True)
class Finding:
    identifier: str
    title: str
    source_url: str
    observed_at: str
    capability: str
    summary: str


@dataclass(frozen=True)
class Gap:
    capability: str
    baseline_score: float
    target_score: float
    importance: float = 1.0


@dataclass(frozen=True)
class Experiment:
    finding_id: str
    capability: str
    title: str
    priority: float
    source_url: str
    status: str = "proposed"


def plan_experiments(findings: Iterable[Finding], gaps: Iterable[Gap]) -> list[Experiment]:
    gap_map = {g.capability: g for g in gaps}
    results = []
    seen = set()
    for finding in findings:
        if not finding.identifier or not finding.title or not finding.source_url.startswith(("https://", "http://")):
            raise ValueError("finding must have an identifier, title and source URL")
        if finding.identifier in seen:
            continue
        seen.add(finding.identifier)
        gap = gap_map.get(finding.capability)
        if gap is None:
            continue
        if not 0 <= gap.baseline_score <= 1 or not 0 <= gap.target_score <= 1 or gap.importance < 0:
            raise ValueError("gap scores must be in [0, 1] and importance nonnegative")
        priority = round(max(0.0, gap.target_score - gap.baseline_score) * gap.importance, 6)
        if priority > 0:
            results.append(Experiment(finding.identifier, finding.capability, finding.title, priority, finding.source_url))
    return sorted(results, key=lambda e: (-e.priority, e.finding_id))


def export_plan(experiments: Iterable[Experiment]) -> str:
    return json.dumps({
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "experiments": [asdict(e) for e in experiments],
    }, indent=2, sort_keys=True)
