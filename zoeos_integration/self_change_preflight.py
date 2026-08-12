from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

from .project_state_snapshot import ProjectStateSnapshot
from .snapshot_change_guard import SnapshotBoundChangeGuard

@dataclass(frozen=True)
class SelfChangePreflightReport:
    ready_to_stage:bool
    reasons:tuple[str,...]
    snapshot_fingerprint:str|None
    plan_fingerprint:str|None
    control_files:tuple[str,...]
    touched_files:tuple[str,...]
    required_tests:tuple[str,...]
    guard_decision:dict
    def to_dict(self): return asdict(self)

class SelfChangePreflight:
    """Combine inspection, snapshot capture and bounded-plan validation without execution."""
    def __init__(self,root,self_inspection_manifest,guard_policy,*,learning_hook=None):
        self.root=Path(root).resolve()
        self.inspection=dict(self_inspection_manifest or {})
        self.guard_policy=dict(guard_policy or {})
        self.snapshots=ProjectStateSnapshot(self.root)
        self.guard=SnapshotBoundChangeGuard(self.root,self.guard_policy)
        self.learning_hook=learning_hook

    def _emit_learning(self,event):
        if self.learning_hook is None: return
        try: self.learning_hook(dict(event))
        except Exception:
            # Learning is advisory. Ledger failure must never alter preflight truth.
            pass

    @staticmethod
    def _plan_fingerprint(plan):
        material={
            "proposal_id":plan.get("proposal_id"),
            "title":plan.get("title"),
            "touched_files":plan.get("touched_files") or [],
            "required_tests":plan.get("required_tests") or [],
            "snapshot_fingerprint":plan.get("snapshot_fingerprint"),
        }
        return hashlib.sha256(json.dumps(material,sort_keys=True,separators=(",",":")).encode()).hexdigest()

    def prepare(self,proposal,*,touched_files,required_tests=None,system_version=None):
        proposal=dict(proposal or {})
        reasons=[]
        control_files=tuple(self.inspection.get("inspect_before_change") or ())
        missing_controls=tuple(x for x in control_files if not (self.root/x).is_file())
        reasons.extend("missing_control_file:"+x for x in missing_controls)

        touched=list(touched_files or [])
        required=list(required_tests or self.guard_policy.get("required_tests") or [])
        scope=list(dict.fromkeys([*control_files,*touched]))
        snapshot=self.snapshots.capture(scope,system_version=system_version)

        plan={
            "proposal_id":proposal.get("proposal_id"),
            "title":proposal.get("title"),
            "reason":proposal.get("reason"),
            "success_condition":proposal.get("success_condition"),
            "snapshot_fingerprint":snapshot["fingerprint"],
            "touched_files":touched,
            "required_tests":required,
        }
        guard=self.guard.validate(plan,snapshot)
        reasons.extend(guard.reasons)

        if proposal.get("executable") is True: reasons.append("planner_proposal_must_be_advisory")
        if not proposal.get("proposal_id"): reasons.append("proposal_id_required")
        if not proposal.get("success_condition"): reasons.append("success_condition_required")

        reasons=tuple(dict.fromkeys(reasons))
        report=SelfChangePreflightReport(
            ready_to_stage=not reasons,
            reasons=reasons,
            snapshot_fingerprint=snapshot.get("fingerprint"),
            plan_fingerprint=self._plan_fingerprint(plan),
            control_files=control_files,
            touched_files=tuple(touched),
            required_tests=tuple(required),
            guard_decision=guard.to_dict(),
        )
        bundle={"snapshot":snapshot,"plan":plan,"report":report.to_dict()}
        self._emit_learning({
            "phase":"prepare",
            "proposal_id":proposal.get("proposal_id"),
            "ready_to_stage":report.ready_to_stage,
            "reasons":list(report.reasons),
            "snapshot_fingerprint":report.snapshot_fingerprint,
            "plan_fingerprint":report.plan_fingerprint,
        })
        return bundle

    def revalidate(self,bundle):
        bundle=dict(bundle or {})
        snapshot=dict(bundle.get("snapshot") or {})
        plan=dict(bundle.get("plan") or {})
        reasons=[]
        comparison=self.snapshots.compare(snapshot)
        if not comparison.ok: reasons.append("project_state_drift")
        guard=self.guard.validate(plan,snapshot)
        reasons.extend(guard.reasons)
        expected=(bundle.get("report") or {}).get("plan_fingerprint")
        actual=self._plan_fingerprint(plan)
        if expected!=actual: reasons.append("plan_fingerprint_mismatch")
        reasons=tuple(dict.fromkeys(reasons))
        result={"ready_to_stage":not reasons,"reasons":reasons,"guard_decision":guard.to_dict()}
        self._emit_learning({
            "phase":"revalidate",
            "proposal_id":plan.get("proposal_id"),
            "ready_to_stage":result["ready_to_stage"],
            "reasons":list(reasons),
            "snapshot_fingerprint":snapshot.get("fingerprint"),
            "plan_fingerprint":actual,
        })
        return result
