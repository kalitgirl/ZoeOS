from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class EvolutionProposalError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class SafeEvolutionProposalEngine:
    PROTECTED_INVARIANTS = {
        "canonical_zoe_identity",
        "single_zoe_avatar",
        "owner_authorization_boundary",
        "stable_validation_gate",
        "no_destructive_unreviewed_changes",
    }

    def propose(self, observations, candidates, *, component_version):
        obs=[dict(x or {}) for x in (observations or [])]
        rows=[dict(x or {}) for x in (candidates or [])]
        reasons=[]
        if not obs: reasons.append("observations_required")
        if not rows: reasons.append("candidate_set_required")
        if len(rows)>64: reasons.append("candidate_set_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        seen=set(); normalized=[]
        for row in rows:
            cid=str(row.get("candidate_id") or "").strip()
            if not cid: reasons.append("candidate_id_required")
            if cid in seen: reasons.append("duplicate_candidate_id")
            seen.add(cid)
            if not str(row.get("title") or "").strip(): reasons.append("candidate_title_required")
            vals={k:float(row.get(k,0 if k!="risk" else 1)) for k in ("benefit","confidence","reversibility","testability","risk")}
            for k,v in vals.items():
                if not 0<=v<=1: reasons.append(k+"_must_be_0_to_1")
            tests=[str(x).strip() for x in (row.get("required_tests") or []) if str(x).strip()]
            rollback=str(row.get("rollback_plan") or "").strip()
            if not tests: reasons.append("required_tests_missing")
            if not rollback: reasons.append("rollback_plan_missing")
            touched=set(row.get("touches_invariants") or [])
            if touched & self.PROTECTED_INVARIANTS:
                reasons.append("protected_invariant_change_forbidden")
            score=.30*vals["benefit"]+.25*vals["confidence"]+.20*vals["testability"]+.15*vals["reversibility"]-.35*vals["risk"]
            normalized.append({
                "candidate_id":cid,"title":str(row.get("title") or ""),"summary":str(row.get("summary") or ""),
                **vals,"required_tests":tests,"rollback_plan":rollback,
                "touches_invariants":sorted(touched),"score":round(score,6)
            })
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionProposalError("|".join(reasons))
        selected=max(normalized,key=lambda x:(x["score"],x["confidence"],x["candidate_id"]))
        failures=sum(1 for x in obs if x.get("outcome")=="failure")
        successes=sum(1 for x in obs if x.get("outcome")=="success")
        out={
            "schema_version":1,"component_version":str(component_version),
            "record_kind":"zoeos_safe_evolution_proposal",
            "learning_summary":{"observations_seen":len(obs),"successful_changes_seen":successes,"failed_changes_seen":failures,"failure_rate":round(failures/max(1,len(obs)),6)},
            "selected_candidate":selected,
            "selection_rule":"benefit_confidence_testability_reversibility_minus_risk",
            "proposal_only":True,"requires_validation_before_execution":True,
            "requires_rollback_plan":True,"requires_explicit_tests":True,
            "protected_invariants":sorted(self.PROTECTED_INVARIANTS),
            "repository_action_performed":False,"code_modified":False,"branch_created":False,
            "push_performed":False,"merge_performed":False,"promotion_performed":False,
        }
        out["evolution_proposal_fingerprint"]=_h(_c(out))
        return out

    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("evolution_proposal_fingerprint") or "")
        m=dict(p); m.pop("evolution_proposal_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("evolution_proposal_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("evolution_proposal_fingerprint_mismatch")
        s=dict(p.get("selected_candidate") or {})
        if not s.get("candidate_id"): reasons.append("selected_candidate_required")
        if not s.get("required_tests"): reasons.append("required_tests_missing")
        if not s.get("rollback_plan"): reasons.append("rollback_plan_missing")
        if not SafeEvolutionProposalEngine.PROTECTED_INVARIANTS.issubset(set(p.get("protected_invariants") or [])):
            reasons.append("protected_invariants_missing")
        for k in ("proposal_only","requires_validation_before_execution","requires_rollback_plan","requires_explicit_tests"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","branch_created","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
