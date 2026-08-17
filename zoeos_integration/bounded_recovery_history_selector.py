from __future__ import annotations
from dataclasses import dataclass,asdict
from pathlib import Path
import hashlib,json

class BoundedRecoveryHistorySelectorError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def _h(data:bytes): return hashlib.sha256(data).hexdigest()

class BoundedRecoveryHistorySelector:
    FILE_NAME="zoeos_runtime_state.json"
    def __init__(self,*,max_candidates=32):
        self.max_candidates=int(max_candidates)
        if self.max_candidates<1 or self.max_candidates>256:
            raise BoundedRecoveryHistorySelectorError("max_candidates_must_be_between_1_and_256")
    @staticmethod
    def _verify_state(state):
        s=dict(state or {}); r=[]; fp=str(s.get("state_fingerprint") or "")
        m=dict(s); m.pop("state_fingerprint",None)
        if s.get("schema_version")!=1:r.append("state_schema_version")
        if len(fp)!=64:r.append("state_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("state_fingerprint_mismatch")
        for k in ("stable_lineage","failed_learning","held_candidates"):
            if not isinstance(s.get(k),list):r.append(k+"_must_be_list")
        return r
    def _inspect(self,item):
        generation=int(item.get("generation") or 0)
        path=Path(str(item.get("path") or "")).expanduser().resolve()
        expected=str(item.get("expected_sha256") or "").lower().strip()
        r=[]
        if generation<=0:r.append("generation_required")
        if path.name!=self.FILE_NAME:r.append("state_artifact_name_mismatch")
        if len(expected)!=64 or any(ch not in "0123456789abcdef" for ch in expected):r.append("expected_sha256_required")
        if not path.is_file():r.append("state_artifact_missing")
        if r:return {"generation":generation,"path":str(path),"valid":False,"reasons":r}
        raw=path.read_bytes(); actual=_h(raw)
        if actual!=expected:return {"generation":generation,"path":str(path),"valid":False,"actual_sha256":actual,"reasons":["state_artifact_checksum_mismatch"]}
        try: artifact=json.loads(raw.decode("utf-8"))
        except Exception:return {"generation":generation,"path":str(path),"valid":False,"actual_sha256":actual,"reasons":["state_artifact_json_invalid"]}
        if artifact.get("schema_version")!=1:r.append("artifact_schema_version")
        if artifact.get("artifact_kind")!="zoeos_runtime_state":r.append("artifact_kind_mismatch")
        if artifact.get("atomic_replace_required") is not True:r.append("atomic_replace_contract_missing")
        if artifact.get("checksum_verification_required") is not True:r.append("checksum_contract_missing")
        if artifact.get("source_code_mutation_allowed") is not False:r.append("source_code_mutation_contract_invalid")
        if artifact.get("repository_action_allowed") is not False:r.append("repository_action_contract_invalid")
        state=dict(artifact.get("state") or {}); r.extend(self._verify_state(state))
        if artifact.get("source_state_fingerprint")!=state.get("state_fingerprint"):r.append("source_state_fingerprint_mismatch")
        return {"generation":generation,"path":str(path),"valid":not r,"actual_sha256":actual,"state_fingerprint":str(state.get("state_fingerprint") or ""),"reasons":list(dict.fromkeys(r))}
    def select(self,history,*,component_version):
        items=list(history or []); r=[]
        if not str(component_version or "").strip():r.append("component_version_required")
        if not items:r.append("history_required")
        if len(items)>self.max_candidates:r.append("history_exceeds_max_candidates")
        gens=[int(x.get("generation") or 0) for x in items]
        if len(gens)!=len(set(gens)):r.append("duplicate_generation")
        if r:raise BoundedRecoveryHistorySelectorError("|".join(dict.fromkeys(r)))
        inspected=[self._inspect(x) for x in items]; valid=[x for x in inspected if x["valid"]]
        if not valid:raise BoundedRecoveryHistorySelectorError("no_valid_recovery_state")
        selected=max(valid,key=lambda x:x["generation"])
        rejected=sorted([{"generation":x["generation"],"path":x["path"],"reasons":x["reasons"]} for x in inspected if not x["valid"]],key=lambda x:x["generation"])
        d={"schema_version":1,"component_version":str(component_version),"decision_kind":"bounded_recovery_history_selection",
           "candidate_count":len(items),"valid_candidate_count":len(valid),"rejected_candidate_count":len(rejected),
           "selected_generation":selected["generation"],"selected_path":selected["path"],"selected_sha256":selected["actual_sha256"],
           "selected_state_fingerprint":selected["state_fingerprint"],"rejected_candidates":rejected,
           "selection_rule":"highest_generation_among_fully_verified_artifacts","corrupt_newer_candidate_causes_safe_fallback":True,
           "selection_advisory_only":True,"file_mutation_performed":False,"repository_action_performed":False,
           "commands_executed":False,"promotion_performed":False}
        d["recovery_selection_fingerprint"]=_h(_c(d)); return d
    @staticmethod
    def verify(d):
        d=dict(d or {}); r=[]; fp=str(d.get("recovery_selection_fingerprint") or "")
        m=dict(d); m.pop("recovery_selection_fingerprint",None)
        if d.get("schema_version")!=1:r.append("schema_version")
        if len(fp)!=64:r.append("recovery_selection_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("recovery_selection_fingerprint_mismatch")
        if int(d.get("selected_generation") or 0)<=0:r.append("selected_generation_required")
        if len(str(d.get("selected_sha256") or ""))!=64:r.append("selected_sha256_required")
        if len(str(d.get("selected_state_fingerprint") or ""))!=64:r.append("selected_state_fingerprint_required")
        if d.get("selection_rule")!="highest_generation_among_fully_verified_artifacts":r.append("selection_rule_mismatch")
        if d.get("corrupt_newer_candidate_causes_safe_fallback") is not True:r.append("safe_fallback_rule_required")
        if d.get("selection_advisory_only") is not True:r.append("selection_advisory_only_required")
        for k in ("file_mutation_performed","repository_action_performed","commands_executed","promotion_performed"):
            if d.get(k) is not False:r.append(k+"_must_be_false")
        return Verification(not r,tuple(dict.fromkeys(r)))
