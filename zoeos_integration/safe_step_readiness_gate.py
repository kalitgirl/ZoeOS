from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json

class SafeStepReadinessGateError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(_canonical(v)).hexdigest()

class SafeStepReadinessGate:
    PROTECTED_BRANCHES={"main","master","production","release"}
    MAX_FILES=12; MAX_TESTS=12

    @staticmethod
    def verify_proposal(p):
        v=dict(p or {}); reasons=[]; fp=str(v.get("safe_step_proposal_fingerprint") or "")
        unsigned=dict(v); unsigned.pop("safe_step_proposal_fingerprint",None)
        if v.get("schema_version")!=1: reasons.append("proposal_schema_version")
        if v.get("record_kind")!="zoeos_prepared_safe_next_step": reasons.append("proposal_record_kind")
        if len(fp)!=64: reasons.append("proposal_fingerprint_missing")
        elif _sha(unsigned)!=fp: reasons.append("proposal_fingerprint_mismatch")
        if v.get("proposal_only") is not True: reasons.append("proposal_only_required")
        for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","promotion_authorized"):
            if v.get(k) is not False: reasons.append(k+"_must_be_false")
        for k in ("files","tests","rollback"):
            if not v.get(k): reasons.append("proposal_"+k+"_required")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))

    def evaluate(self,proposal,observed_state,test_evidence,*,component_version):
        if not self.verify_proposal(proposal).ok: raise SafeStepReadinessGateError("proposal_not_verified")
        version=str(component_version or "").strip()
        if not version: raise SafeStepReadinessGateError("component_version_required")
        s=dict(observed_state or {}); ev=[dict(x or {}) for x in (test_evidence or [])]; reasons=[]
        branch=str(s.get("branch") or "").strip(); head=str(s.get("head_sha") or "").strip(); repo=str(s.get("repository_full_name") or "").strip()
        if not repo: reasons.append("repository_identity_required")
        if not branch: reasons.append("branch_required")
        if branch in self.PROTECTED_BRANCHES: reasons.append("protected_branch_forbidden")
        if len(head)!=40: reasons.append("head_sha_required")
        if s.get("working_tree_clean") is not True: reasons.append("working_tree_must_be_clean")
        if s.get("network_required") is True: reasons.append("network_required_forbidden")
        if s.get("untrusted_commands_required") is True: reasons.append("untrusted_commands_forbidden")
        files=sorted({str(x).strip() for x in proposal.get("files",[]) if str(x).strip()})
        tests=sorted({str(x).strip() for x in proposal.get("tests",[]) if str(x).strip()})
        if len(files)>self.MAX_FILES: reasons.append("file_scope_too_large")
        if len(tests)>self.MAX_TESTS: reasons.append("test_scope_too_large")
        by={}
        for item in ev:
            name=str(item.get("test") or "").strip()
            if not name: reasons.append("test_evidence_name_required"); continue
            if name in by: reasons.append("duplicate_test_evidence")
            by[name]=item
        if sorted(by)!=tests: reasons.append("exact_test_set_required")
        for name in tests:
            item=by.get(name,{})
            if item.get("passed") is not True: reasons.append("test_failed:"+name)
            if len(str(item.get("evidence_sha256") or ""))!=64: reasons.append("test_evidence_sha256_required:"+name)
        out={"schema_version":1,"component_version":version,"record_kind":"zoeos_safe_step_readiness_decision","ready":not reasons,
             "reasons":list(dict.fromkeys(reasons)),"candidate_id":proposal.get("candidate_id"),
             "safe_step_proposal_fingerprint":proposal["safe_step_proposal_fingerprint"],"repository_full_name":repo,
             "branch":branch,"head_sha":head,"working_tree_clean":s.get("working_tree_clean") is True,"files":files,"tests":tests,
             "test_evidence":[{"test":n,"passed":by.get(n,{}).get("passed") is True,"evidence_sha256":str(by.get(n,{}).get("evidence_sha256") or "")} for n in tests],
             "rollback":proposal.get("rollback"),"readiness_only":True,"execution_authorized":False,"repository_mutation_authorized":False,
             "network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,
             "release_authorized":False,"promotion_authorized":False}
        out["readiness_fingerprint"]=_sha(out); return out

    @staticmethod
    def verify(d):
        v=dict(d or {}); reasons=[]; fp=str(v.get("readiness_fingerprint") or ""); u=dict(v); u.pop("readiness_fingerprint",None)
        if v.get("schema_version")!=1: reasons.append("schema_version")
        if v.get("record_kind")!="zoeos_safe_step_readiness_decision": reasons.append("record_kind")
        if len(fp)!=64: reasons.append("readiness_fingerprint_missing")
        elif _sha(u)!=fp: reasons.append("readiness_fingerprint_mismatch")
        if v.get("readiness_only") is not True: reasons.append("readiness_only_required")
        for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized"):
            if v.get(k) is not False: reasons.append(k+"_must_be_false")
        if v.get("ready") is True and v.get("reasons"): reasons.append("ready_decision_cannot_have_reasons")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
