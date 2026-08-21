from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json
from .validation_learning_summary_builder import ValidationLearningSummaryBuilder
class SafeStepProposalBuilderError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha256(v): return hashlib.sha256(v).hexdigest()
class SafeStepProposalBuilder:
    MAX_CANDIDATES=32; MAX_FILES=12; MAX_TESTS=12
    def build(self, learning_summary, candidates, *, component_version):
        summary=dict(learning_summary or {})
        if not ValidationLearningSummaryBuilder.verify(summary).ok: raise SafeStepProposalBuilderError("learning_summary_not_verified")
        version=str(component_version or "").strip()
        if not version: raise SafeStepProposalBuilderError("component_version_required")
        rows=[dict(x or {}) for x in (candidates or [])]
        if not rows: raise SafeStepProposalBuilderError("candidate_steps_required")
        if len(rows)>self.MAX_CANDIDATES: raise SafeStepProposalBuilderError("candidate_step_limit_exceeded")
        accepted=[]; rejected=[]
        for i,row in enumerate(rows):
            r=self._inspect_candidate(row,i); (accepted if r["accepted"] else rejected).append(r)
        if not accepted: raise SafeStepProposalBuilderError("no_safe_candidate_available")
        accepted.sort(key=lambda x:(x["risk_score"],len(x["files"]),len(x["tests"]),x["candidate_id"]))
        s=accepted[0]
        p={"schema_version":1,"component_version":version,"record_kind":"zoeos_prepared_safe_next_step","candidate_id":s["candidate_id"],"title":s["title"],"intent":s["intent"],"files":s["files"],"tests":s["tests"],"rollback":s["rollback"],"risk_score":s["risk_score"],"selection_reasons":s["selection_reasons"],"rejected_candidate_count":len(rejected),"learning_summary_fingerprint":summary["learning_summary_fingerprint"],"learning_rules_applied":list(summary.get("reusable_rules") or []),"next_step_guidance":summary.get("next_step_guidance"),"proposal_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"promotion_authorized":False}
        p["safe_step_proposal_fingerprint"]=_sha256(_canonical(p)); return p
    def _inspect_candidate(self,row,index):
        cid=str(row.get("candidate_id") or f"candidate-{index+1}").strip(); title=str(row.get("title") or "").strip(); intent=str(row.get("intent") or "").strip()
        files=sorted({str(x).strip() for x in (row.get("files") or []) if str(x).strip()}); tests=sorted({str(x).strip() for x in (row.get("tests") or []) if str(x).strip()}); rollback=str(row.get("rollback") or "").strip()
        reasons=[]
        if not title: reasons.append("title_required")
        if not intent: reasons.append("intent_required")
        if not files: reasons.append("files_required")
        if len(files)>self.MAX_FILES: reasons.append("file_scope_too_large")
        if not tests: reasons.append("tests_required")
        if len(tests)>self.MAX_TESTS: reasons.append("test_scope_too_large")
        if not rollback: reasons.append("rollback_required")
        for key,msg in [("destructive","destructive_change_forbidden"),("requires_network","network_dependency_forbidden"),("requires_untrusted_commands","untrusted_command_required"),("touches_unrelated_repository","unrelated_repository_forbidden"),("requires_promotion","promotion_required")]:
            if bool(row.get(key)): reasons.append(msg)
        risk=len(files)*2+len(tests)+(3 if row.get("changes_existing_files") else 0)+(3 if row.get("changes_runtime_behavior") else 0)
        return {"accepted":not reasons,"candidate_id":cid,"title":title,"intent":intent,"files":files,"tests":tests,"rollback":rollback,"risk_score":risk,"selection_reasons":["verified_learning_summary","explicit_tests","explicit_rollback","bounded_file_scope","no_network_dependency","no_destructive_or_promotion_authority"],"rejection_reasons":reasons}
    @staticmethod
    def verify(p):
        v=dict(p or {}); reasons=[]; fp=str(v.get("safe_step_proposal_fingerprint") or ""); m=dict(v); m.pop("safe_step_proposal_fingerprint",None)
        if v.get("schema_version")!=1: reasons.append("schema_version")
        if v.get("record_kind")!="zoeos_prepared_safe_next_step": reasons.append("record_kind")
        if len(fp)!=64: reasons.append("safe_step_proposal_fingerprint_missing")
        elif _sha256(_canonical(m))!=fp: reasons.append("safe_step_proposal_fingerprint_mismatch")
        for k in ("candidate_id","files","tests","rollback","learning_summary_fingerprint"):
            if not v.get(k): reasons.append(k+"_required")
        for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","promotion_authorized"):
            if v.get(k) is not False: reasons.append(k+"_must_be_false")
        if v.get("proposal_only") is not True: reasons.append("proposal_only_required")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
