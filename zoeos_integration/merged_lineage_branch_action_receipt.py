from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class MergedLineageBranchActionReceiptError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class MergedLineageBranchActionReceipt:
    @staticmethod
    def _verify_preparation(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("merged_lineage_next_step_fingerprint") or ""); m=dict(p); m.pop("merged_lineage_next_step_fingerprint",None)
        if p.get("schema_version")!=1: reasons.append("preparation_schema_version")
        if len(fp)!=64: reasons.append("merged_lineage_next_step_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("merged_lineage_next_step_fingerprint_mismatch")
        parent=str(p.get("selected_parent_sha") or ""); source=str(p.get("selected_source_kind") or ""); rank=int(p.get("selected_source_rank") or 0)
        if len(parent)!=40: reasons.append("selected_parent_sha_required")
        if p.get("branch_base_sha")!=parent: reasons.append("branch_base_must_equal_selected_parent")
        if source not in {"verified_candidate","verified_merge_commit"}: reasons.append("selected_source_kind_invalid")
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if p.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        if source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if p.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        for k in ("branch_base_must_equal_selected_parent","selection_source_kind_must_be_preserved","selection_source_rank_must_be_preserved","selection_revalidation_required","preparation_only"):
            if p.get(k) is not True: reasons.append(k+"_required")
        for k in ("branch_created","files_modified","repository_action_performed","push_performed","merge_performed","promotion_performed"):
            if p.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,preparation,observation,*,component_version):
        p=dict(preparation or {}); o=dict(observation or {}); reasons=list(self._verify_preparation(p))
        branch=str(o.get("branch_name") or "").strip(); base=str(o.get("base_sha") or "").strip(); head=str(o.get("initial_head_sha") or "").strip(); source=str(o.get("selected_source_kind") or "").strip(); rank=int(o.get("selected_source_rank") or 0)
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if o.get("action")!="create_branch": reasons.append("action_must_be_create_branch")
        if o.get("success") is not True: reasons.append("success_required")
        if branch!=str(p.get("suggested_branch_name") or ""): reasons.append("observed_branch_name_mismatch")
        if base!=str(p.get("selected_parent_sha") or ""): reasons.append("observed_base_sha_mismatch")
        if head!=base: reasons.append("initial_head_must_equal_base_sha")
        if source!=str(p.get("selected_source_kind") or ""): reasons.append("observed_source_kind_mismatch")
        if rank!=int(p.get("selected_source_rank") or 0): reasons.append("observed_source_rank_mismatch")
        if o.get("files_modified") is not False: reasons.append("branch_creation_observation_must_not_claim_file_modification")
        if o.get("commits_created") is not False: reasons.append("branch_creation_observation_must_not_claim_commit_creation")
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise MergedLineageBranchActionReceiptError("|".join(reasons))
        ident={"merged_lineage_next_step_fingerprint":p["merged_lineage_next_step_fingerprint"],"branch_name":branch,"base_sha":base,"initial_head_sha":head,"selected_source_kind":source,"selected_source_rank":rank}
        r={"schema_version":1,"component_version":str(component_version),"record_kind":"merged_lineage_branch_action_receipt","merged_lineage_next_step_fingerprint":p["merged_lineage_next_step_fingerprint"],"stable_parent_selection_fingerprint":p["stable_parent_selection_fingerprint"],"selected_parent_sha":p["selected_parent_sha"],"selected_source_kind":source,"selected_source_rank":rank,"merged_lineage_choice_preserved":p["merged_lineage_choice_preserved"],"branch_name":branch,"base_sha":base,"initial_head_sha":head,"action":"create_branch","success":True,"branch_creation_observed":True,"branch_started_at_selected_verified_parent":True,"selection_source_identity_preserved":True,"selection_revalidated_at_branch_boundary":True,"files_modified":False,"commits_created":False,"receipt_is_evidence_only":True,"repository_action_performed_by_component":False,"push_performed":False,"merge_performed":False,"promotion_performed":False,"dedupe_key":_h(_c(ident))}
        r["branch_action_receipt_fingerprint"]=_h(_c(r)); return r
    @staticmethod
    def verify(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("branch_action_receipt_fingerprint") or ""); m=dict(r); m.pop("branch_action_receipt_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("schema_version")
        if len(fp)!=64: reasons.append("branch_action_receipt_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("branch_action_receipt_fingerprint_mismatch")
        if r.get("base_sha")!=r.get("selected_parent_sha"): reasons.append("base_must_equal_selected_parent")
        if r.get("initial_head_sha")!=r.get("base_sha"): reasons.append("initial_head_must_equal_base")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        for k in ("branch_creation_observed","branch_started_at_selected_verified_parent","selection_source_identity_preserved","selection_revalidated_at_branch_boundary","receipt_is_evidence_only"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("files_modified","commits_created","repository_action_performed_by_component","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
