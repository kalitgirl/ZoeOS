from __future__ import annotations
import hashlib, json

def _fp(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(",",":"), ensure_ascii=False).encode()).hexdigest()

class CycleResumeGuard:
    """Decide whether a checkpointed self-improvement cycle may safely resume."""
    def evaluate(self, ledger, current_snapshot, *, component_version):
        if not component_version: raise ValueError("component_version_required")
        l=dict(ledger or {}); lf=l.get("cycle_ledger_fingerprint",""); lu=dict(l); lu.pop("cycle_ledger_fingerprint",None)
        if l.get("record_kind")!="zoeos_self_improvement_cycle_ledger" or len(lf)!=64 or _fp(lu)!=lf: raise ValueError("ledger_not_verified")
        s=dict(current_snapshot or {}); sf=s.get("snapshot_fingerprint",""); su=dict(s); su.pop("snapshot_fingerprint",None)
        if s.get("record_kind")!="zoeos_project_state_snapshot" or len(sf)!=64 or _fp(su)!=sf: raise ValueError("snapshot_not_verified")
        if s.get("working_tree_clean") is not True: raise ValueError("working_tree_not_clean")
        checkpoints=list(l.get("checkpoints") or []); stopped=l.get("cycle_stopped") is True; complete=l.get("cycle_complete") is True; next_stage=l.get("next_stage_order"); blockers=[]
        if stopped: blockers.append("cycle_already_stopped")
        if complete: blockers.append("cycle_already_complete")
        if next_stage is None and not stopped and not complete: blockers.append("missing_next_stage")
        decision={"schema_version":1,"component_version":component_version,"record_kind":"zoeos_cycle_resume_decision","source_cycle_ledger_fingerprint":lf,"current_snapshot_fingerprint":sf,"completed_stage_count":len(checkpoints),"next_stage_order":next_stage,"resume_allowed":not blockers,"blockers":blockers,"required_next_action":"resume_at_checkpointed_stage" if not blockers else "start_fresh_cycle_inspection","resume_guard_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
        decision["cycle_resume_decision_fingerprint"]=_fp(decision); return decision

    @staticmethod
    def verify(d):
        v=dict(d or {}); f=v.get("cycle_resume_decision_fingerprint",""); u=dict(v); u.pop("cycle_resume_decision_fingerprint",None)
        if v.get("record_kind")!="zoeos_cycle_resume_decision" or len(f)!=64 or _fp(u)!=f: return False
        if v.get("resume_guard_only") is not True: return False
        allowed=v.get("resume_allowed") is True
        if allowed and v.get("blockers"): return False
        if not allowed and not v.get("blockers"): return False
        return all(v.get(k) is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized"))
