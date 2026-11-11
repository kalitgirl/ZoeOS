"""One-shot ZoeOS research cycle: collect, classify, plan, record, report.

Runs only with explicit feed URLs and a local benchmark snapshot. Intended for
scheduled execution by an external orchestrator; no self-scheduling or deployment.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from zoeos_integration.research_feed import collect_feed
from zoeos_integration.research_pipeline import run_pipeline
from zoeos_integration.research_history import record_plan, make_report


def run_cycle(*, feeds: list[str], benchmarks: str | Path, workspace: str | Path) -> dict:
    if not feeds:
        raise ValueError("at least one approved feed is required")
    root = Path(workspace)
    root.mkdir(parents=True, exist_ok=True)
    findings = {}
    errors = []
    for feed in feeds:
        try:
            for item in collect_feed(feed):
                findings.setdefault(item["identifier"], item)
        except (OSError, ValueError, UnicodeError) as exc:
            errors.append({"feed": feed, "error": type(exc).__name__})
    if errors and not findings:
        raise RuntimeError("all research feeds failed")
    snapshot = root / "findings.json"
    snapshot.write_text(json.dumps(list(findings.values()), indent=2) + "\n", encoding="utf-8")
    plan = run_pipeline(snapshot, benchmarks)
    (root / "plan.json").write_text(plan + "\n", encoding="utf-8")
    result = record_plan(root / "history.json", plan)
    (root / "report.md").write_text(make_report(root / "history.json"), encoding="utf-8")
    return {"findings": len(findings), "feed_errors": errors, **result}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one ZoeOS research improvement cycle")
    parser.add_argument("--feed", action="append", required=True)
    parser.add_argument("--benchmarks", required=True)
    parser.add_argument("--workspace", required=True)
    args = parser.parse_args()
    print(json.dumps(run_cycle(feeds=args.feed, benchmarks=args.benchmarks, workspace=args.workspace), sort_keys=True))


if __name__ == "__main__":
    main()
