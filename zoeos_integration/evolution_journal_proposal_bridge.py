from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class EvolutionJournalProposalBridgeError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class EvolutionJournalProposalBridge:
    PROTECTED_INVARIANTS={"canonical_zoe_identity","single_zoe_avatar","owner_authorization_boundary","stable_validation_gate","no_destructive_unreviewed_changes"}
    @staticmethod
    def _verify_entry(e):
        e=dict(e or {}); reasons=[]; fp=str(e.get("evolution_journal_fingerprint") or ""); m=dict(e); m.pop("evolution_journal_fingerprint",None)
        if e.get("schema_version")!=1: reasons.append("journal_schema_version")
        if len(fp)!=64: reasons.append("journal_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("journal_fingerprint_mismatch")
        if e.get("outcome") not in {"success","failure","rollback"}: reasons.append("journal_outcome_invalid")
        for k in ("tests_run","lesson","next_safe_step"):
            if not e.get(k): reasons.append("journal_"+k+"_required")
        for k in ("learning_signal_ready","safe_for_future_proposal_ranking","journal_only"):
            if e.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if e.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,journal_entries,candidates,*,component_version):
        entries=[dict(x or {}) for x in journal_entries or []]; rows=[dict(x or {}) for x in candidates or []]; reasons=[]
        if not entries: reasons.append("journal_entries_required")
        if not rows: reasons.append("candidate_set_required")
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        fps=set()
        for e in entries:
            reasons.extend(self._verify_entry(e)); fp=str(e.get("evolution_journal_fingerprint") or "")
            if fp in fps: reasons.append("duplicate_journal_entry")
            fps.add(fp)
        failures=sum(e.get("outcome")=="failure" for e in entries); rollbacks=sum(e.get("outcome")=="rollback" for e in entries); successes=sum(e.get("outcome")=="success" for e in entries)
        mean=round(sum(float(e.get("confidence_after",0)) for e in entries)/max(1,len(entries)),6)
        neg=round((failures+1.5*rollbacks)/max(1,len(entries)),6)
        norm=[]; seen=set()
        for row in rows:
            cid=str(row.get("candidate_id") or "").strip(); title=str(row.get("title") or "").strip()
            if not cid: reasons.append("candidate_id_required")
            if cid in seen: reasons.append("duplicate_candidate_id")
            seen.add(cid)
            if not title: reasons.append("candidate_title_required")
            benefit=float(row.get("benefit",0)); confidence=float(row.get("confidence",0)); reversibility=float(row.get("reversibility",0)); testability=float(row.get("testability",0)); risk=float(row.get("risk",1))
            for n,v in (("benefit",benefit),("confidence",confidence),("reversibility",reversibility),("testability",testability),("risk",risk)):
                if not 0<=v<=1: reasons.append(n+"_must_be_0_to_1")
            tests=[str(x).strip() for x in row.get("required_tests") or [] if str(x).strip()]; rollback=str(row.get("rollback_plan") or "").strip()
            if not tests: reasons.append("required_tests_missing")
            if not rollback: reasons.append("rollback_plan_missing")
            touched=set(row.get("touches_invariants") or [])
            if touched & self.PROTECTED_INVARIANTS: reasons.append("protected_invariant_change_forbidden")
            arisk=min(1.0,risk+0.25*neg+0.20*(1.0-mean)); score=0.30*benefit+0.25*confidence+0.20*testability+0.15*reversibility-0.35*arisk
            norm.append({"candidate_id":cid,"title":title,"summary":str(row.get("summary") or ""),"benefit":round(benefit,6),"confidence":round(confidence,6),"reversibility":round(reversibility,6),"testability":round(testability,6),"base_risk":round(risk,6),"adaptive_risk":round(arisk,6),"required_tests":tests,"rollback_plan":rollback,"touches_invariants":sorted(touched),"score":round(score,6)})
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise EvolutionJournalProposalBridgeError("|".join(reasons))
        selected=max(norm,key=lambda x:(x["score"],x["confidence"],x["candidate_id"]))
        r={"schema_version":1,"component_version":str(component_version),"record_kind":"zoeos_evolution_journal_proposal_bridge","journal_entry_count":len(entries),"journal_fingerprints":sorted(fps),"learning_summary":{"successes":successes,"failures":failures,"rollbacks":rollbacks,"mean_confidence_after":mean,"negative_evidence_rate":neg},"selected_candidate":selected,"selection_rule":"benefit_confidence_testability_reversibility_minus_adaptive_risk","adaptive_risk_uses_verified_history":True,"protected_invariants":sorted(self.PROTECTED_INVARIANTS),"requires_independent_validation_before_execution":True,"requires_tests_and_rollback":True,"proposal_input_only":True,"repository_action_performed":False,"code_modified":False,"project_command_executed":False,"branch_created":False,"staging_performed":False,"commit_created":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        r["evolution_bridge_fingerprint"]=_h(_c(r)); return r
    @staticmethod
    def verify(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("evolution_bridge_fingerprint") or ""); m=dict(r); m.pop("evolution_bridge_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("evolution_bridge_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("evolution_bridge_fingerprint_mismatch")
        if not r.get("journal_fingerprints"): reasons.append("journal_fingerprints_required")
        if not dict(r.get("selected_candidate") or {}).get("candidate_id"): reasons.append("selected_candidate_required")
        if not EvolutionJournalProposalBridge.PROTECTED_INVARIANTS.issubset(set(r.get("protected_invariants") or [])): reasons.append("protected_invariants_missing")
        for k in ("adaptive_risk_uses_verified_history","requires_independent_validation_before_execution","requires_tests_and_rollback","proposal_input_only"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","code_modified","project_command_executed","branch_created","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
