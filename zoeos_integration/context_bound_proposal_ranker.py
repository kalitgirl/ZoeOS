from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class ContextBoundProposalRankerError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _canonical(value): return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
def _sha256(value): return hashlib.sha256(value).hexdigest()

class ContextBoundProposalRanker:
    PROTECTED_INVARIANTS={"canonical_zoe_identity","single_zoe_avatar","owner_authorization_boundary","stable_validation_gate","no_destructive_unreviewed_changes"}
    @staticmethod
    def _verify_context(context):
        c=dict(context or {}); reasons=[]; fp=str(c.get("proposal_context_fingerprint") or ""); m=dict(c); m.pop("proposal_context_fingerprint",None)
        if c.get("schema_version")!=1: reasons.append("context_schema_version")
        if len(fp)!=64: reasons.append("proposal_context_fingerprint_missing")
        elif _sha256(_canonical(m))!=fp: reasons.append("proposal_context_fingerprint_mismatch")
        if c.get("read_only_context") is not True: reasons.append("read_only_context_required")
        if c.get("execution_authorized") is not False: reasons.append("context_execution_authorized_must_be_false")
        if c.get("new_proposal_permitted") is not True: reasons.append("new_proposal_not_permitted")
        if c.get("blockers"): reasons.append("context_blockers_present")
        if c.get("clean_repository") is not True: reasons.append("clean_repository_required")
        if c.get("protected_branch") is not False: reasons.append("protected_branch_rejected")
        if not c.get("reusable_rules"): reasons.append("reusable_rules_required")
        if c.get("proposal_posture") not in {"normal","conservative"}: reasons.append("proposal_posture_invalid")
        for k in ("code_modified","repository_action_performed","network_action_performed","project_command_executed","commit_created","push_performed"):
            if c.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def rank(self,context,candidates,*,component_version):
        c=dict(context or {}); rows=[dict(x or {}) for x in (candidates or [])]; reasons=list(self._verify_context(c))
        if not rows: reasons.append("candidate_set_required")
        if len(rows)>32: reasons.append("candidate_set_too_large")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        failure=float(c.get("historical_failure_rate") or 0); posture_penalty=.10 if c.get("proposal_posture")=="conservative" else 0.0; learned=set(str(x) for x in c.get("reusable_rules") or []); seen=set(); ranked=[]
        for row in rows:
            cid=str(row.get("candidate_id") or "").strip(); title=str(row.get("title") or "").strip()
            if not cid: reasons.append("candidate_id_required")
            if cid in seen: reasons.append("duplicate_candidate_id")
            seen.add(cid)
            if not title: reasons.append("candidate_title_required")
            vals={}
            for key,default in (("benefit",0),("confidence",0),("reversibility",0),("testability",0),("risk",1)):
                try: vals[key]=float(row.get(key,default))
                except (TypeError,ValueError): vals[key]=-1
                if not 0<=vals[key]<=1: reasons.append(key+"_must_be_0_to_1")
            tests=[str(x).strip() for x in (row.get("required_tests") or []) if str(x).strip()]; rollback=str(row.get("rollback_plan") or "").strip()
            if not tests: reasons.append("required_tests_missing")
            if not rollback: reasons.append("rollback_plan_missing")
            touched=set(str(x) for x in (row.get("touches_invariants") or []))
            if touched & self.PROTECTED_INVARIANTS: reasons.append("protected_invariant_change_forbidden")
            rules=set(str(x) for x in (row.get("satisfies_rules") or [])); alignment=len(rules & learned)/max(1,len(learned)); adaptive=min(1.0,vals["risk"]+.30*failure+posture_penalty+.15*(1-alignment))
            score=.30*vals["benefit"]+.24*vals["confidence"]+.19*vals["testability"]+.14*vals["reversibility"]+.13*alignment-.35*adaptive
            ranked.append({"candidate_id":cid,"title":title,"summary":str(row.get("summary") or "").strip(),"benefit":round(vals["benefit"],6),"confidence":round(vals["confidence"],6),"reversibility":round(vals["reversibility"],6),"testability":round(vals["testability"],6),"base_risk":round(vals["risk"],6),"adaptive_risk":round(adaptive,6),"rule_alignment":round(alignment,6),"matched_reusable_rules":sorted(rules & learned),"required_tests":tests,"rollback_plan":rollback,"touches_invariants":sorted(touched),"score":round(score,6)})
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ContextBoundProposalRankerError("|".join(reasons))
        ranked=sorted(ranked,key=lambda x:(-x["score"],-x["confidence"],x["candidate_id"]))
        out={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_context_bound_proposal_ranking","source_proposal_context_fingerprint":c["proposal_context_fingerprint"],"source_head_sha":c["head_sha"],"source_branch":c["current_branch"],"proposal_posture":c["proposal_posture"],"historical_failure_rate":round(failure,6),"reusable_rules":sorted(learned),"ranked_candidates":ranked,"selected_candidate":ranked[0],"selection_rule":"benefit_confidence_testability_reversibility_rule_alignment_minus_adaptive_risk","protected_invariants":sorted(self.PROTECTED_INVARIANTS),"context_binding_verified":True,"tests_and_rollback_required":True,"ranking_only":True,"execution_authorized":False,"code_modified":False,"repository_action_performed":False,"network_action_performed":False,"project_command_executed":False,"commit_created":False,"push_performed":False}
        out["context_bound_ranking_fingerprint"]=_sha256(_canonical(out)); return out
    @staticmethod
    def verify(result):
        r=dict(result or {}); reasons=[]; fp=str(r.get("context_bound_ranking_fingerprint") or ""); m=dict(r); m.pop("context_bound_ranking_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("context_bound_ranking_fingerprint_missing")
        elif _sha256(_canonical(m))!=fp: reasons.append("context_bound_ranking_fingerprint_mismatch")
        if not r.get("ranked_candidates"): reasons.append("ranked_candidates_required")
        if not dict(r.get("selected_candidate") or {}).get("candidate_id"): reasons.append("selected_candidate_required")
        for k in ("context_binding_verified","tests_and_rollback_required","ranking_only"):
            if r.get(k) is not True: reasons.append(k+"_required")
        if r.get("execution_authorized") is not False: reasons.append("execution_authorized_must_be_false")
        for k in ("code_modified","repository_action_performed","network_action_performed","project_command_executed","commit_created","push_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
