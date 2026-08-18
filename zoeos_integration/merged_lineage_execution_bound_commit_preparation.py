from __future__ import annotations
from dataclasses import dataclass, asdict
import hashlib, json
class MergedLineageExecutionBoundCommitPreparationError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class MergedLineageExecutionBoundCommitPreparation:
    @staticmethod
    def _verify_execution_receipt(r):
        r=dict(r or {}); reasons=[]; fp=str(r.get("file_write_execution_fingerprint") or ""); m=dict(r); m.pop("file_write_execution_fingerprint",None)
        if r.get("schema_version")!=1: reasons.append("execution_receipt_schema_version")
        if len(fp)!=64: reasons.append("file_write_execution_fingerprint_missing")
        elif _h(_c(m))!=fp: reasons.append("file_write_execution_fingerprint_mismatch")
        paths=list(r.get("written_paths") or []); hashes=dict(r.get("written_hashes") or {})
        if int(r.get("write_count") or 0)!=len(paths): reasons.append("write_count_mismatch")
        if set(paths)!=set(hashes): reasons.append("written_hash_map_mismatch")
        source=str(r.get("selected_source_kind") or ""); rank=int(r.get("selected_source_rank") or 0)
        if source=="verified_merge_commit":
            if rank!=1: reasons.append("verified_merge_source_rank_must_be_one")
            if r.get("merged_lineage_choice_preserved") is not True: reasons.append("merged_lineage_choice_must_be_preserved")
        elif source=="verified_candidate":
            if rank!=0: reasons.append("verified_candidate_source_rank_must_be_zero")
            if r.get("merged_lineage_choice_preserved") is not False: reasons.append("candidate_choice_must_not_claim_merge_lineage")
        else: reasons.append("selected_source_kind_invalid")
        for k in ("all_targets_were_absent_before_write","all_content_hashes_matched_before_write","all_post_write_hashes_verified","atomic_file_replacement_used","workspace_only_file_mutation","selection_source_identity_preserved_through_execution"):
            if r.get(k) is not True: reasons.append(k+"_required")
        for k in ("repository_action_performed","git_command_executed","staging_performed","commit_created","push_performed","merge_performed","promotion_performed"):
            if r.get(k) is not False: reasons.append(k+"_must_be_false")
        return tuple(dict.fromkeys(reasons))
    def build(self,execution_receipt,observed_changes,*,commit_message,component_version):
        r=dict(execution_receipt or {}); obs=[dict(x or {}) for x in (observed_changes or [])]; reasons=list(self._verify_execution_receipt(r)); msg=str(commit_message or '').strip()
        if not msg: reasons.append('commit_message_required')
        if len(msg)>120: reasons.append('commit_message_too_long')
        if not str(component_version or '').strip(): reasons.append('component_version_required')
        expected=dict(r.get('written_hashes') or {}); seen=set(); norm=[]
        for row in obs:
            path=str(row.get('path') or '').strip(); status=str(row.get('status') or '').strip(); hs=str(row.get('sha256') or '').strip().lower()
            if path in seen: reasons.append('duplicate_observed_path')
            seen.add(path)
            if status!='added': reasons.append('only_added_changes_allowed')
            if len(hs)!=64 or any(ch not in '0123456789abcdef' for ch in hs): reasons.append('observed_sha256_required')
            norm.append({'path':path,'status':status,'sha256':hs})
        if set(seen)!=set(expected): reasons.append('observed_change_set_mismatch')
        for row in norm:
            if row['path'] in expected and row['sha256']!=expected[row['path']]: reasons.append('observed_hash_mismatch')
        reasons=tuple(dict.fromkeys(reasons))
        if reasons: raise MergedLineageExecutionBoundCommitPreparationError('|'.join(reasons))
        norm.sort(key=lambda x:x['path'])
        p={'schema_version':1,'component_version':str(component_version),'record_kind':'merged_lineage_execution_bound_commit_preparation','file_write_execution_fingerprint':r['file_write_execution_fingerprint'],'file_write_preparation_fingerprint':r['file_write_preparation_fingerprint'],'branch_action_receipt_fingerprint':r['branch_action_receipt_fingerprint'],'branch_name':r['branch_name'],'selected_parent_sha':r['selected_parent_sha'],'selected_source_kind':r['selected_source_kind'],'selected_source_rank':int(r['selected_source_rank']),'merged_lineage_choice_preserved':r['merged_lineage_choice_preserved'],'selection_source_identity_preserved_through_commit_preparation':True,'observed_change_count':len(norm),'observed_changes':norm,'commit_message':msg,'changed_files_exactly_match_execution_receipt':True,'changed_hashes_exactly_match_execution_receipt':True,'added_only':True,'staging_permitted_next':True,'staging_performed':False,'commit_created':False,'repository_action_performed':False,'push_performed':False,'merge_performed':False,'promotion_performed':False,'preparation_only':True}
        p['commit_preparation_fingerprint']=_h(_c(p)); return p
    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]; fp=str(p.get('commit_preparation_fingerprint') or ''); m=dict(p); m.pop('commit_preparation_fingerprint',None)
        if p.get('schema_version')!=1: reasons.append('schema_version')
        if len(fp)!=64: reasons.append('commit_preparation_fingerprint_missing')
        elif _h(_c(m))!=fp: reasons.append('commit_preparation_fingerprint_mismatch')
        source=str(p.get('selected_source_kind') or ''); rank=int(p.get('selected_source_rank') or 0)
        if source=='verified_merge_commit':
            if rank!=1: reasons.append('verified_merge_source_rank_must_be_one')
            if p.get('merged_lineage_choice_preserved') is not True: reasons.append('merged_lineage_choice_must_be_preserved')
        elif source=='verified_candidate':
            if rank!=0: reasons.append('verified_candidate_source_rank_must_be_zero')
        else: reasons.append('selected_source_kind_invalid')
        if int(p.get('observed_change_count') or 0)!=len(p.get('observed_changes') or []): reasons.append('observed_change_count_mismatch')
        for k in ('selection_source_identity_preserved_through_commit_preparation','changed_files_exactly_match_execution_receipt','changed_hashes_exactly_match_execution_receipt','added_only','staging_permitted_next','preparation_only'):
            if p.get(k) is not True: reasons.append(k+'_required')
        for k in ('staging_performed','commit_created','repository_action_performed','push_performed','merge_performed','promotion_performed'):
            if p.get(k) is not False: reasons.append(k+'_must_be_false')
        return Verification(not reasons,tuple(dict.fromkeys(reasons)))
