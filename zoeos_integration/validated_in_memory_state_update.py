from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass,asdict
import hashlib,json
from .route_specific_validation_handlers import RouteSpecificValidationHandlers

class ValidatedInMemoryStateUpdateError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()

class ValidatedInMemoryStateUpdate:
    ALLOWED_HANDLERS={
        "stable_lineage_admission_precheck":"stable_lineage",
        "failed_candidate_quarantine_precheck":"failed_learning",
        "candidate_validation_recheck_preparation":"held_candidates",
    }

    def __init__(self,*,capacity=64):
        self.capacity=int(capacity)
        if self.capacity<3 or self.capacity>1024:
            raise ValidatedInMemoryStateUpdateError("capacity_must_be_between_3_and_1024")

    @staticmethod
    def new_state():
        s={"schema_version":1,"stable_lineage":[],"failed_learning":[],"held_candidates":[]}
        s["state_fingerprint"]=_h(_c(s))
        return s

    @staticmethod
    def _state_reasons(state):
        s=dict(state or {}); r=[]
        fp=str(s.get("state_fingerprint") or "")
        m=dict(s); m.pop("state_fingerprint",None)
        if s.get("schema_version")!=1:r.append("state_schema_version")
        if len(fp)!=64:r.append("state_fingerprint_missing")
        elif _h(_c(m))!=fp:r.append("state_fingerprint_mismatch")
        for k in ("stable_lineage","failed_learning","held_candidates"):
            if not isinstance(s.get(k),list):r.append(k+"_must_be_list")
        return r

    def apply(self,state,handler_result,*,component_version):
        before=deepcopy(dict(state or {})); result=dict(handler_result or {})
        reasons=self._state_reasons(before)+list(RouteSpecificValidationHandlers.verify(result).reasons)
        if not str(component_version or "").strip():reasons.append("component_version_required")
        if result.get("validation_passed") is not True:reasons.append("passing_handler_validation_required")
        handler=str(result.get("handler_kind") or "")
        bucket=self.ALLOWED_HANDLERS.get(handler)
        if bucket is None:reasons.append("unsupported_handler_kind")
        candidate=str(result.get("candidate_sha") or "")
        parent=str(result.get("verified_parent_sha") or "")
        if len(candidate)!=40:reasons.append("candidate_sha_required")
        if len(parent)!=40:reasons.append("verified_parent_sha_required")
        if candidate==parent and candidate:reasons.append("candidate_must_differ_from_parent")
        total=sum(len(before.get(k) or []) for k in ("stable_lineage","failed_learning","held_candidates"))
        if total>=self.capacity:reasons.append("state_capacity_reached")
        for k in ("stable_lineage","failed_learning","held_candidates"):
            for row in before.get(k) or []:
                if str(row.get("candidate_sha") or "")==candidate and k!=bucket:
                    reasons.append("candidate_state_conflict")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise ValidatedInMemoryStateUpdateError("|".join(reasons))

        identity={"handler_validation_fingerprint":result["handler_validation_fingerprint"],
                  "candidate_sha":candidate,"handler_kind":handler}
        entry={"candidate_sha":candidate,"verified_parent_sha":parent,"handler_kind":handler,
               "handler_validation_fingerprint":result["handler_validation_fingerprint"],
               "dedupe_key":_h(_c(identity))}
        after=deepcopy(before)
        existing={str(x.get("dedupe_key") or "") for x in after[bucket]}
        appended=entry["dedupe_key"] not in existing
        if appended: after[bucket].append(entry)
        m=dict(after); m.pop("state_fingerprint",None); after["state_fingerprint"]=_h(_c(m))

        receipt={"schema_version":1,"component_version":str(component_version),
                 "operation_kind":"bounded_in_memory_state_update",
                 "handler_validation_fingerprint":result["handler_validation_fingerprint"],
                 "handler_kind":handler,"candidate_sha":candidate,"verified_parent_sha":parent,
                 "target_bucket":bucket,"entry_appended":appended,"duplicate_replay":not appended,
                 "before_state_fingerprint":before["state_fingerprint"],
                 "after_state_fingerprint":after["state_fingerprint"],
                 "in_memory_mutation_performed":appended,
                 "file_mutation_performed":False,"repository_action_performed":False,
                 "commands_executed":False,"write_actions":[],
                 "execution_authority":False,"file_modification_authority":False,
                 "branch_creation_authority":False,"staging_authority":False,
                 "push_authority":False,"merge_authority":False,"promotion_authority":False}
        receipt["state_update_receipt_fingerprint"]=_h(_c(receipt))
        return after,receipt

    @staticmethod
    def verify_receipt(r):
        r=dict(r or {}); reasons=[]
        fp=str(r.get("state_update_receipt_fingerprint") or "")
        m=dict(r); m.pop("state_update_receipt_fingerprint",None)
        if r.get("schema_version")!=1:reasons.append("schema_version")
        if len(fp)!=64:reasons.append("state_update_receipt_fingerprint_missing")
        elif _h(_c(m))!=fp:reasons.append("state_update_receipt_fingerprint_mismatch")
        appended=r.get("entry_appended") is True
        if r.get("duplicate_replay") is not (not appended):reasons.append("duplicate_replay_state_mismatch")
        if r.get("in_memory_mutation_performed") is not appended:reasons.append("in_memory_mutation_claim_mismatch")
        if r.get("file_mutation_performed") is not False:reasons.append("file_mutation_performed_must_be_false")
        if r.get("repository_action_performed") is not False:reasons.append("repository_action_performed_must_be_false")
        if r.get("commands_executed") is not False:reasons.append("commands_executed_must_be_false")
        if list(r.get("write_actions") or []):reasons.append("write_actions_must_be_empty")
        for k in ("execution_authority","file_modification_authority","branch_creation_authority",
                  "staging_authority","push_authority","merge_authority","promotion_authority"):
            if r.get(k) is not False:reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
