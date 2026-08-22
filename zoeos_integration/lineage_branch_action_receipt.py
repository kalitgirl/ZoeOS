from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .lineage_bound_next_step_preparation import LineageBoundNextStepPreparation
class LineageBranchActionReceiptError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class LineageBranchActionReceipt:
    def build(self,preparation,observation,*,component_version):
        p=dict(preparation or {}); o=dict(observation or {}); r=list(LineageBoundNextStepPreparation.verify(p).reasons)
        branch=str(o.get("branch_name") or "").strip(); base=str(o.get("base_sha") or "").strip(); head=str(o.get("head_sha") or "").strip()
        if not str(component_version or "").strip():r.append("component_version_required")
        if branch!=str(p.get("suggested_branch_name") or ""):r.append("observed_branch_name_mismatch")
        if base!=str(p.get("branch_base_sha") or ""):r.append("observed_base_sha_mismatch")
        if head!=base:r.append("initial_branch_head_must_equal_base_sha")
        if len(head)!=40:r.append("head_sha_required")
        if o.get("action")!="create_branch":r.append("action_must_be_create_branch")
        if o.get("success") is not True:r.append("success_required")
        if o.get("files_modified") is not False:r.append("files_modified_must_be_false")
        if o.get("commits_created") is not False:r.append("commits_created_must_be_false")
        r=tuple(dict.fromkeys(r))
        if r: raise LineageBranchActionReceiptError("|".join(r))
        identity={"preparation_fingerprint":p["next_step_preparation_fingerprint"],"branch_name":branch,"base_sha":base,"head_sha":head,"action":"create_branch"}
        out={"schema_version":1,"component_version":str(component_version),"source":"lineage_bound_next_step_preparation","next_step_preparation_fingerprint":p["next_step_preparation_fingerprint"],"baseline_adapter_fingerprint":p["baseline_adapter_fingerprint"],"lineage_snapshot_fingerprint":p["lineage_snapshot_fingerprint"],"selected_parent_sha":p["selected_parent_sha"],"failed_candidate_shas":list(p.get("failed_candidate_shas") or []),"branch_name":branch,"base_sha":base,"head_sha":head,"action":"create_branch","success":True,"branch_creation_observed":True,"branch_head_matches_prepared_base":True,"files_modified":False,"commits_created":False,"receipt_is_evidence_only":True,"dedupe_key":_h(_c(identity)),"execution_authority":False,"file_modification_authority":False,"branch_creation_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False,"claims_files_modified":False,"claims_commits_created":False}
        out["repository_action_receipt_fingerprint"]=_h(_c(out)); return out
    @staticmethod
    def verify(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("repository_action_receipt_fingerprint") or ""); m=dict(r); m.pop("repository_action_receipt_fingerprint",None)
        if r.get("schema_version")!=1:reasons.append("schema_version")
        if len(fp)!=64:reasons.append("repository_action_receipt_fingerprint_missing")
        elif _h(_c(m))!=fp:reasons.append("repository_action_receipt_fingerprint_mismatch")
        for k in ("next_step_preparation_fingerprint","baseline_adapter_fingerprint","lineage_snapshot_fingerprint","dedupe_key"):
            if len(str(r.get(k) or ""))!=64:reasons.append(k+"_required")
        if r.get("action")!="create_branch":reasons.append("action_must_be_create_branch")
        if r.get("success") is not True:reasons.append("success_required")
        if r.get("branch_creation_observed") is not True:reasons.append("branch_creation_observed_required")
        if r.get("branch_head_matches_prepared_base") is not True:reasons.append("branch_head_match_required")
        if r.get("base_sha")!=r.get("head_sha"):reasons.append("branch_sha_lineage_mismatch")
        if r.get("head_sha")!=r.get("selected_parent_sha"):reasons.append("head_must_equal_selected_parent")
        if r.get("files_modified") is not False:reasons.append("files_modified_must_be_false")
        if r.get("commits_created") is not False:reasons.append("commits_created_must_be_false")
        if r.get("receipt_is_evidence_only") is not True:reasons.append("receipt_must_be_evidence_only")
        for k in ("execution_authority","file_modification_authority","branch_creation_authority","staging_authority","push_authority","merge_authority","promotion_authority","claims_files_modified","claims_commits_created"):
            if r.get(k) is not False:reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
