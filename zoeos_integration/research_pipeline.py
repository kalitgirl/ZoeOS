"""Run ZoeOS's research classification and experiment planning offline.

Input snapshots are collected separately by the authorised feed collector.
No network access, model calls, code execution or repository mutation occurs.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from zoeos_integration.research_classification import classify_findings
from zoeos_integration.research_evidence import EvidenceError, _load_json
from zoeos_integration.evolution_research import Finding, Gap, plan_experiments, export_plan


def run_pipeline(findings_path: str | Path, benchmarks_path: str | Path) -> str:
    raw_findings = _load_json(findings_path)
    raw_benchmarks = _load_json(benchmarks_path)
    if not isinstance(raw_findings, list) or not isinstance(raw_benchmarks, list):
        raise EvidenceError("findings and benchmarks must be JSON arrays")
    if len(raw_findings) > 1000 or len(raw_benchmarks) > 1000:
        raise EvidenceError("too many evidence entries")
    try:
        classified = classify_findings(raw_findings)
        findings = [Finding(**item) for item in classified]
        gaps = [Gap(**item) for item in raw_benchmarks]
    except (TypeError, KeyError) as exc:
        raise EvidenceError("invalid research evidence schema") from exc
    return export_plan(plan_experiments(findings, gaps))


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline ZoeOS research evolution pipeline")
    parser.add_argument("--findings", required=True)
    parser.add_argument("--benchmarks", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = run_pipeline(args.findings, args.benchmarks)
    Path(args.output).write_text(output + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
