from __future__ import annotations
import hashlib,json

class ReadinessLearningHookError(ValueError): pass

def _sha(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

class ReadinessLearningHook:
    @staticmethod
    def verify_readiness(d):
        v=dict(d or {}); reasons=[]; fp=str(v.get("readiness_fingerprint") or ""); u=dict(v); u.pop("readiness_fingerprint",None)
        if v.get("schema_version")!=1: reasons.append("schema_version")
        if v.get("record_kind")!="zoeos_safe_step_readiness_decision": reasons.append("record_kind")
        if len(fp)!=64 or _sha(u)!=fp: reasons.append("readiness_fingerprint_invalid")
        if v.get("readiness_only") is not True: reasons.append("readiness_only_required")
        for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized"):
            if v.get(k) is not False: reasons.append(k+"_must_be_false")
        if v.get("ready") is True and v.get("reasons"): reasons.append("ready_with_reasons")
        if v.get("ready") is False and not v.get("reasons"): reasons.append("blocked_without_reasons")
        return not reasons,reasons
    def learn(self,d,*,component_version):
        ok,_=self.verify_readiness(d)
        if not ok: raise ReadinessLearningHookError("readiness_decision_not_verified")
        version=str(component_version or "").strip()
        if not version: raise ReadinessLearningHookError("component_version_required")
        reasons=sorted({str(x).strip() for x in d.get("reasons",[]) if str(x).strip()})
        mapping={"protected_branch_forbidden":"prepare changes only on an isolated non-protected branch","working_tree_must_be_clean":"require a clean working tree before readiness evaluation","exact_test_set_required":"collect evidence for exactly the tests declared by the proposal","network_required_forbidden":"prefer a local offline implementation path","untrusted_commands_forbidden":"replace untrusted project commands with explicit reviewed validation steps"}
        ready=d.get("ready") is True
        lessons=["preserve exact repository-state binding for future readiness checks","preserve exact passing-test evidence and SHA-256 fingerprints"] if ready else sorted({mapping.get(r,"resolve readiness blocker before retrying: "+r) for r in reasons})
        out={"schema_version":1,"component_version":version,"record_kind":"zoeos_readiness_learning_record","source_readiness_fingerprint":d["readiness_fingerprint"],"candidate_id":d.get("candidate_id"),"repository_full_name":d.get("repository_full_name"),"branch":d.get("branch"),"head_sha":d.get("head_sha"),"outcome":"ready" if ready else "blocked","blocker_reasons":reasons,"success_delta":1 if ready else 0,"failure_delta":0 if ready else 1,"reusable_lessons":lessons,"learning_only":True,"execution_authorized":False,"repository_mutation_authorized":False,"network_authorized":False,"project_command_authorized":False,"push_authorized":False,"merge_authorized":False,"release_authorized":False,"promotion_authorized":False}
        out["readiness_learning_fingerprint"]=_sha(out); return out
    @staticmethod
    def verify(r):
        v=dict(r or {}); fp=str(v.get("readiness_learning_fingerprint") or ""); u=dict(v); u.pop("readiness_learning_fingerprint",None)
        if len(fp)!=64 or _sha(u)!=fp: return False
        if v.get("record_kind")!="zoeos_readiness_learning_record" or v.get("learning_only") is not True or not v.get("reusable_lessons"): return False
        if (v.get("success_delta"),v.get("failure_delta")) not in ((1,0),(0,1)): return False
        return all(v.get(k) is False for k in ("execution_authorized","repository_mutation_authorized","network_authorized","project_command_authorized","push_authorized","merge_authorized","release_authorized","promotion_authorized"))
