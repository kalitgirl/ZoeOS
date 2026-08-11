from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import json

from .project_state_snapshot import ProjectStateSnapshot

@dataclass(frozen=True)
class ChangeGuardDecision:
    accepted:bool
    reasons:tuple[str,...]
    snapshot_fingerprint:str|None=None
    touched_files:tuple[str,...]=()
    required_tests:tuple[str,...]=()
    def to_dict(self): return asdict(self)

class SnapshotBoundChangeGuard:
    """Fail-closed validator for bounded ZoeOS self-change plans."""
    def __init__(self,root,policy):
        self.root=Path(root).resolve()
        self.policy=dict(policy or {})
        self.snapshots=ProjectStateSnapshot(self.root)

    @classmethod
    def from_policy_file(cls,root,path):
        policy=json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(root,policy)

    @staticmethod
    def _norm(path):
        p=Path(str(path))
        if p.is_absolute() or ".." in p.parts:
            raise ValueError("change_plan_path_escape")
        return p.as_posix()

    def validate(self,plan,snapshot):
        reasons=[]
        plan=dict(plan or {})
        snapshot=dict(snapshot or {})

        expected_fingerprint=str(snapshot.get("fingerprint") or "")
        supplied_fingerprint=str(plan.get("snapshot_fingerprint") or "")
        if not expected_fingerprint:
            reasons.append("snapshot_fingerprint_missing")
        elif supplied_fingerprint!=expected_fingerprint:
            reasons.append("snapshot_fingerprint_mismatch")

        comparison=self.snapshots.compare(snapshot)
        if not comparison.ok:
            reasons.append("project_state_drift")
            reasons.extend("snapshot_changed:"+x for x in comparison.changed)
            reasons.extend("snapshot_missing:"+x for x in comparison.missing)
            reasons.extend("snapshot_added:"+x for x in comparison.added)

        raw_files=plan.get("touched_files")
        if not isinstance(raw_files,list) or not raw_files:
            reasons.append("touched_files_required")
            files=[]
        else:
            files=[]
            for item in raw_files:
                try:
                    files.append(self._norm(item))
                except ValueError:
                    reasons.append("change_plan_path_escape")

        max_files=int(self.policy.get("max_files",20))
        if len(files)>max_files:
            reasons.append("excessive_scope")

        allowed=tuple(self.policy.get("allowed_prefixes") or ())
        if allowed:
            for rel in files:
                if not any(rel.startswith(prefix) for prefix in allowed):
                    reasons.append("target_outside_allowed_scope:"+rel)

        protected=set(self.policy.get("protected_paths") or ())
        for rel in files:
            if rel in protected:
                reasons.append("protected_path:"+rel)

        snapshot_paths=set(snapshot.get("files") or {}) | set(snapshot.get("missing") or [])
        for rel in files:
            if rel not in snapshot_paths:
                reasons.append("target_not_in_snapshot:"+rel)

        if plan.get("commands"):
            reasons.append("commands_forbidden")
        if plan.get("shell"):
            reasons.append("shell_execution_forbidden")

        tests=plan.get("required_tests")
        if not isinstance(tests,list) or not tests:
            reasons.append("required_tests_missing")
            tests=[]
        else:
            tests=[str(x).strip() for x in tests if str(x).strip()]
            if not tests:
                reasons.append("required_tests_missing")

        required_policy_tests=set(self.policy.get("required_tests") or ())
        missing_policy_tests=sorted(required_policy_tests-set(tests))
        reasons.extend("required_test_missing:"+x for x in missing_policy_tests)

        deduped=tuple(dict.fromkeys(reasons))
        return ChangeGuardDecision(
            not deduped,
            deduped,
            expected_fingerprint or None,
            tuple(files),
            tuple(tests),
        )
