from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
import json
import re

from .execution_learning import (
    ExecutionLearningLedger,
    ExecutionLedgerIntegrityError,
)

@dataclass
class StepProposal:
    proposal_id: str
    title: str
    reason: str
    risk: str
    success_condition: str
    required_inputs: list[str]
    blocked_by: list[str]
    score: int
    executable: bool = False
    source: str = "static"

    def to_dict(self):
        return asdict(self)

class NextStepPlanner:
    """
    Advisory self-development planner.

    Fixed safety priority:
      1. missing control files
      2. deterministic release/development failures
      3. verified execution-learning signals
      4. static safe backlog

    Learning changes ranking only. It never makes a proposal executable and
    never overrides readiness, permissions, change-plan validation, tests or
    release promotion.
    """

    def __init__(
        self,
        root,
        *,
        execution_ledger_path=None,
        execution_learning_min_count=2,
    ):
        self.root = Path(root)
        self.execution_ledger_path = (
            Path(execution_ledger_path)
            if execution_ledger_path is not None
            else self.root / "EXECUTION_LEARNING.jsonl"
        )
        self.execution_learning_min_count = max(2, int(execution_learning_min_count))

    def _json(self, name, default=None):
        p = self.root / name
        if not p.exists():
            return default
        return json.loads(p.read_text(encoding="utf-8"))

    def _ledger(self, name="DEVELOPMENT_LEDGER.jsonl"):
        p = self.root / name
        if not p.exists():
            return []
        out = []
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except Exception:
                    pass
        return out

    @staticmethod
    def _safe_id(value):
        text = re.sub(r"[^a-z0-9]+", "_", str(value).lower()).strip("_")
        return text[:80] or "unknown"

    def _execution_learning(self):
        if not self.execution_ledger_path.exists():
            return {
                "status": "absent",
                "record_count": 0,
                "signals": [],
                "error": None,
            }

        ledger = ExecutionLearningLedger(self.execution_ledger_path)
        verification = ledger.verify_integrity()
        if not verification.ok:
            return {
                "status": "corrupt",
                "record_count": verification.record_count,
                "signals": [],
                "error": {
                    "bad_line": verification.bad_line,
                    "reason": verification.reason,
                },
            }

        try:
            signals = ledger.learning_signals(
                min_count=self.execution_learning_min_count
            )
        except ExecutionLedgerIntegrityError as exc:
            return {
                "status": "corrupt",
                "record_count": verification.record_count,
                "signals": [],
                "error": {"reason": str(exc)},
            }

        return {
            "status": "verified",
            "record_count": verification.record_count,
            "signals": signals,
            "error": None,
        }

    def inspect_state(self):
        manifest = self._json("SELF_INSPECTION_MANIFEST.json", {}) or {}
        required = manifest.get("inspect_before_change", [])
        missing = [x for x in required if not (self.root / x).exists()]

        outcomes = self._ledger()
        failures = Counter()
        for event in outcomes:
            checks = (
                event.get("metadata", {}).get("failed_checks")
                or event.get("failed_checks")
                or []
            )
            for check in checks:
                failures[check] += 1

        learning = self._execution_learning()

        return {
            "control_files_ok": not missing,
            "missing_control_files": missing,
            "prior_outcome_count": len(outcomes),
            "failure_counts": dict(failures),
            "required_validation": manifest.get("required_validation", []),
            "execution_learning_status": learning["status"],
            "execution_learning_record_count": learning["record_count"],
            "execution_learning_signals": learning["signals"],
            "execution_learning_error": learning["error"],
        }

    def _learning_proposals(self, state):
        proposals = []
        if state["execution_learning_status"] != "verified":
            return proposals

        for signal in state["execution_learning_signals"]:
            kind = signal.get("kind")
            key = str(signal.get("key") or "unknown")
            count = int(signal.get("count") or 0)

            if kind == "recurring_blocker":
                proposals.append(StepProposal(
                    proposal_id="investigate_execution_blocker_" + self._safe_id(key),
                    title=f"Investigate recurring skill blocker: {key}",
                    reason=f"{key} blocked {count} verified skill execution attempts.",
                    risk="low",
                    success_condition=(
                        "A deterministic test reproduces the blocker and a bounded "
                        "fix or configuration recommendation prevents recurrence."
                    ),
                    required_inputs=[],
                    blocked_by=[],
                    score=min(94, 82 + count),
                    executable=False,
                    source="verified_execution_learning",
                ))

            elif kind == "recurring_runtime_failure":
                proposals.append(StepProposal(
                    proposal_id="harden_runtime_failure_" + self._safe_id(key),
                    title=f"Harden recurring runtime failure: {key}",
                    reason=f"{key} occurred in {count} verified started skill executions.",
                    risk="low",
                    success_condition=(
                        "A deterministic regression test reproduces the failure class "
                        "and verifies a bounded recovery or prevention path."
                    ),
                    required_inputs=[],
                    blocked_by=[],
                    score=min(93, 81 + count),
                    executable=False,
                    source="verified_execution_learning",
                ))

        return proposals

    def propose(self):
        state = self.inspect_state()

        if not state["control_files_ok"]:
            p = StepProposal(
                "repair_control_files",
                "Repair missing control files",
                "Self-development must not proceed with an incomplete control plane.",
                "low",
                "All inspect_before_change files exist.",
                state["missing_control_files"],
                state["missing_control_files"],
                100,
                False,
                "control_plane",
            )
            return {"state": state, "recommended": p.to_dict(), "alternatives": []}

        proposals = []

        common = sorted(
            state["failure_counts"].items(),
            key=lambda x: (-x[1], x[0])
        )
        if common:
            check, count = common[0]
            proposals.append(StepProposal(
                "harden_" + self._safe_id(check),
                f"Harden repeated check: {check}",
                f"{check} has failed {count} prior promotion cycle(s).",
                "low",
                f"A deterministic regression test reproduces and prevents the {check} failure.",
                [],
                [],
                96,
                False,
                "release_validation_history",
            ))

        proposals.extend(self._learning_proposals(state))

        proposals += [
            StepProposal(
                "add_project_state_snapshot",
                "Add canonical project-state snapshot",
                "A compact machine-readable snapshot lets ZoeOS compare expected and actual project state before proposing edits.",
                "low",
                "Snapshot generation is deterministic and detects a changed/missing control file.",
                [],
                [],
                80,
                False,
                "static",
            ),
            StepProposal(
                "add_dry_run_change_plan",
                "Add dry-run change-plan validator",
                "Before editing, ZoeOS should validate scope, touched files and required tests.",
                "low",
                "Unsafe or unrelated target files are rejected in a deterministic test.",
                [],
                [],
                75,
                False,
                "static",
            ),
        ]

        proposals.sort(key=lambda p: (-p.score, p.proposal_id))
        return {
            "state": state,
            "recommended": proposals[0].to_dict(),
            "alternatives": [p.to_dict() for p in proposals[1:]],
        }
