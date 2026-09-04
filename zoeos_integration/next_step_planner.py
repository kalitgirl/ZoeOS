from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Mapping
import hashlib
import json
import re

from .execution_learning import ExecutionLearningLedger, ExecutionLedgerIntegrityError
from .next_step_capabilities import inspect_capability_backlog
from .preflight_learning import PreflightLearningLedger, PreflightLedgerIntegrityError

PLANNER_EVIDENCE_SCHEMA = "zoeos.next-step-planner-evidence.v1"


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


def _fingerprint(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_planner_evidence(proposal_result: Mapping[str, Any]) -> dict[str, Any]:
    """Bind deterministic advisory planner inputs and the selected proposal."""
    state = dict(proposal_result.get("state") or {})
    recommended = dict(proposal_result.get("recommended") or {})
    result: dict[str, Any] = {
        "schema": PLANNER_EVIDENCE_SCHEMA,
        "backlog_status": state.get("next_step_backlog_status"),
        "backlog_fingerprint_sha256": state.get("next_step_backlog_fingerprint_sha256"),
        "completed_backlog_proposals": list(state.get("completed_backlog_proposals") or []),
        "pending_backlog_proposals": list(state.get("pending_backlog_proposals") or []),
        "recommended_proposal_id": recommended.get("proposal_id"),
        "recommended_source": recommended.get("source"),
        "recommended_executable": recommended.get("executable"),
        "prior_outcome_count": int(state.get("prior_outcome_count") or 0),
        "failure_counts": dict(state.get("failure_counts") or {}),
        "execution_learning_status": state.get("execution_learning_status"),
        "execution_learning_record_count": int(state.get("execution_learning_record_count") or 0),
        "preflight_learning_status": state.get("preflight_learning_status"),
        "preflight_learning_record_count": int(state.get("preflight_learning_record_count") or 0),
        "authority": {
            "mode": "advisory_only",
            "may_execute_commands": False,
            "may_edit_files": False,
            "may_stage_or_push": False,
            "may_merge": False,
            "may_promote": False,
        },
    }
    result["fingerprint_sha256"] = _fingerprint(result)
    return result


class NextStepPlanner:
    """Advisory planner with verified execution, preflight and capability-state inputs."""

    def __init__(
        self,
        root,
        *,
        execution_ledger_path=None,
        execution_learning_min_count=2,
        preflight_ledger_path=None,
        preflight_learning_min_count=2,
    ):
        self.root = Path(root)
        self.execution_ledger_path = Path(execution_ledger_path) if execution_ledger_path else self.root / "EXECUTION_LEARNING.jsonl"
        self.execution_learning_min_count = max(2, int(execution_learning_min_count))
        self.preflight_ledger_path = Path(preflight_ledger_path) if preflight_ledger_path else self.root / "PREFLIGHT_LEARNING.jsonl"
        self.preflight_learning_min_count = max(2, int(preflight_learning_min_count))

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
            return {"status":"absent","record_count":0,"signals":[],"error":None}
        ledger = ExecutionLearningLedger(self.execution_ledger_path)
        verification = ledger.verify_integrity()
        if not verification.ok:
            return {"status":"corrupt","record_count":verification.record_count,"signals":[],"error":{"reason":verification.reason}}
        try:
            signals = ledger.learning_signals(min_count=self.execution_learning_min_count)
        except ExecutionLedgerIntegrityError as exc:
            return {"status":"corrupt","record_count":verification.record_count,"signals":[],"error":{"reason":str(exc)}}
        return {"status":"verified","record_count":verification.record_count,"signals":signals,"error":None}

    def _preflight_learning(self):
        if not self.preflight_ledger_path.exists():
            return {"status":"absent","record_count":0,"signals":[],"error":None}
        ledger = PreflightLearningLedger(self.preflight_ledger_path)
        verification = ledger.verify_integrity()
        if not verification.ok:
            return {"status":"corrupt","record_count":verification.record_count,"signals":[],"error":{"reason":verification.reason}}
        try:
            signals = ledger.learning_signals(min_count=self.preflight_learning_min_count)
        except PreflightLedgerIntegrityError as exc:
            return {"status":"corrupt","record_count":verification.record_count,"signals":[],"error":{"reason":str(exc)}}
        return {"status":"verified","record_count":verification.record_count,"signals":signals,"error":None}

    def inspect_state(self):
        manifest = self._json("SELF_INSPECTION_MANIFEST.json", {}) or {}
        required = manifest.get("inspect_before_change", [])
        missing = [x for x in required if not (self.root / x).exists()]

        failures = Counter()
        outcomes = self._ledger()
        for event in outcomes:
            checks = event.get("metadata", {}).get("failed_checks") or event.get("failed_checks") or []
            for check in checks:
                failures[check] += 1

        execution = self._execution_learning()
        preflight = self._preflight_learning()
        backlog = inspect_capability_backlog(self.root)
        return {
            "control_files_ok": not missing,
            "missing_control_files": missing,
            "prior_outcome_count": len(outcomes),
            "failure_counts": dict(failures),
            "required_validation": manifest.get("required_validation", []),
            "execution_learning_status": execution["status"],
            "execution_learning_record_count": execution["record_count"],
            "execution_learning_signals": execution["signals"],
            "execution_learning_error": execution["error"],
            "preflight_learning_status": preflight["status"],
            "preflight_learning_record_count": preflight["record_count"],
            "preflight_learning_signals": preflight["signals"],
            "preflight_learning_error": preflight["error"],
            "next_step_backlog_status": backlog["status"],
            "next_step_backlog_fingerprint_sha256": backlog["fingerprint_sha256"],
            "next_step_backlog_error": backlog["error"],
            "completed_backlog_proposals": [item["proposal_id"] for item in backlog["completed"]],
            "pending_backlog_proposals": [item["proposal_id"] for item in backlog["pending"]],
            "next_step_backlog_candidates": backlog["pending"],
        }

    def _execution_proposals(self, state):
        if state["execution_learning_status"] != "verified":
            return []
        proposals = []
        for signal in state["execution_learning_signals"]:
            kind = signal.get("kind")
            key = str(signal.get("key") or "unknown")
            count = int(signal.get("count") or 0)
            if kind == "recurring_blocker":
                proposals.append(StepProposal(
                    "investigate_execution_blocker_" + self._safe_id(key),
                    f"Investigate recurring skill blocker: {key}",
                    f"{key} blocked {count} verified skill execution attempts.",
                    "low",
                    "A deterministic test reproduces the blocker and a bounded fix or configuration recommendation prevents recurrence.",
                    [], [], min(94, 82 + count), False, "verified_execution_learning",
                ))
            elif kind == "recurring_runtime_failure":
                proposals.append(StepProposal(
                    "harden_runtime_failure_" + self._safe_id(key),
                    f"Harden recurring runtime failure: {key}",
                    f"{key} occurred in {count} verified started skill executions.",
                    "low",
                    "A deterministic regression test reproduces the failure class and verifies a bounded recovery or prevention path.",
                    [], [], min(93, 81 + count), False, "verified_execution_learning",
                ))
        return proposals

    def _preflight_proposals(self, state):
        if state["preflight_learning_status"] != "verified":
            return []
        proposals = []
        for signal in state["preflight_learning_signals"]:
            key = str(signal.get("key") or "unknown")
            count = int(signal.get("count") or 0)
            proposals.append(StepProposal(
                "harden_preflight_" + self._safe_id(key),
                f"Harden recurring preflight failure: {key}",
                f"{key} blocked {count} verified self-change preflight attempt(s).",
                "low",
                "A deterministic regression reproduces the preflight failure and verifies a bounded prevention or recovery path.",
                [], [], min(95, 84 + count), False, "verified_preflight_learning",
            ))
        return proposals

    @staticmethod
    def _legacy_static_proposals():
        return [
            StepProposal(
                "add_project_state_snapshot","Add canonical project-state snapshot",
                "A compact machine-readable snapshot lets ZoeOS compare expected and actual project state before proposing edits.",
                "low","Snapshot generation is deterministic and detects a changed/missing control file.",[],[],80,False,"static_legacy",
            ),
            StepProposal(
                "add_dry_run_change_plan","Add dry-run change-plan validator",
                "Before editing, ZoeOS should validate scope, touched files and required tests.",
                "low","Unsafe or unrelated target files are rejected in a deterministic test.",[],[],75,False,"static_legacy",
            ),
        ]

    def _capability_proposals(self, state):
        status = state.get("next_step_backlog_status")
        if status == "invalid":
            reason = str(state.get("next_step_backlog_error") or "unknown")
            return [StepProposal(
                "repair_next_step_capability_backlog",
                "Repair next-step capability backlog",
                f"Capability-aware planning is blocked because the backlog is invalid: {reason}.",
                "low",
                "The backlog validates deterministically with unique advisory candidates and safe completion markers.",
                ["NEXT_STEP_CAPABILITY_BACKLOG.json"], [reason], 99, False, "control_plane",
            )]
        if status == "absent":
            return self._legacy_static_proposals()

        proposals = [StepProposal(
            item["proposal_id"], item["title"], item["reason"], item["risk"],
            item["success_condition"], list(item.get("required_inputs") or []), [],
            int(item["score"]), False, "capability_backlog",
        ) for item in state.get("next_step_backlog_candidates") or []]
        if not proposals:
            proposals.append(StepProposal(
                "inspect_next_uncovered_validation_gap",
                "Inspect the next uncovered validation gap",
                "All declared capability-backlog candidates are complete, so ZoeOS should inspect verified outcomes and validation coverage instead of inventing duplicate work.",
                "low",
                "A bounded unimplemented capability or recurring verified failure is identified with an explicit deterministic success condition.",
                [], [], 60, False, "capability_backlog_exhausted",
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
                100, False, "control_plane",
            )
            return {"state":state,"recommended":p.to_dict(),"alternatives":[]}

        proposals = []
        common = sorted(state["failure_counts"].items(), key=lambda x:(-x[1],x[0]))
        if common:
            check, count = common[0]
            proposals.append(StepProposal(
                "harden_" + self._safe_id(check),
                f"Harden repeated check: {check}",
                f"{check} has failed {count} prior promotion cycle(s).",
                "low",
                f"A deterministic regression test reproduces and prevents the {check} failure.",
                [], [], 96, False, "release_validation_history",
            ))

        proposals.extend(self._execution_proposals(state))
        proposals.extend(self._preflight_proposals(state))
        proposals.extend(self._capability_proposals(state))
        proposals.sort(key=lambda p:(-p.score,p.proposal_id))
        return {"state":state,"recommended":proposals[0].to_dict(),"alternatives":[p.to_dict() for p in proposals[1:]]}
