"""Offline, reproducible evidence ingestion for Zoe's research planner.

Inputs are local JSON snapshots collected by an authorised research process.
This deliberately performs no network access and never executes source text.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

from zoeos_integration.evolution_research import Finding, Gap, export_plan, plan_experiments


class EvidenceError(ValueError):
    pass


def _load_json(path: str | Path):
    path = Path(path)
    if path.stat().st_size > 2_000_000:
        raise EvidenceError("evidence file exceeds 2 MB")
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def build_research_plan(findings_path: str | Path, benchmarks_path: str | Path) -> str:
    findings_data = _load_json(findings_path)
    benchmark_data = _load_json(benchmarks_path)
    if not isinstance(findings_data, list) or not isinstance(benchmark_data, list):
        raise EvidenceError("inputs must be JSON arrays")
    if len(findings_data) > 1000 or len(benchmark_data) > 1000:
        raise EvidenceError("too many evidence entries")
    try:
        findings = [Finding(**item) for item in findings_data]
        gaps = [Gap(**item) for item in benchmark_data]
    except (TypeError, KeyError) as exc:
        raise EvidenceError("invalid evidence schema") from exc
    return export_plan(plan_experiments(findings, gaps))


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Generate ZoeOS research experiments from local evidence")
    parser.add_argument("--findings", required=True, help="JSON array of source-backed research findings")
    parser.add_argument("--benchmarks", required=True, help="JSON array of capability benchmark gaps")
    parser.add_argument("--output", required=True, help="Destination for proposed experiment plan")
    args = parser.parse_args()
    result = build_research_plan(args.findings, args.benchmarks)
    Path(args.output).write_text(result + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
