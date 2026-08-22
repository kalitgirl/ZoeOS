from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .safe_next_step_preparation import SafeNextStepPreparation

class RepositoryActionReceiptError(ValueError): pass

@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)

def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _sha(v): return hashlib.sha256(v).hexdigest()

class RepositoryActionReceipt:
    """Seal caller-supplied evidence of one real branch creation against one exact v1.21.3 preparation."""

    def build(self,preparation,observation,*,component_version):
        p=dict(preparation or {}); o=dict(observation or {}); rs=list(SafeNextStepPreparation.verify(p).reasons)
        if not str(component_version or '').strip(): rs.append('component_version_required')
        expected_branch=str(p.get('suggested_branch_name') or '')
        expected_base=str(p.get('branch_base_sha') or '')
        branch=str(o.get('branch_name') or '').strip()
        base=str(o.get('base_sha') or '').strip()
        head=str(o.get('head_sha') or '').strip()
        action=str(o.get('action') or '').strip()
        success=o.get('success')
        if action!='create_branch': rs.append('action_must_be_create_branch')
        if success is not True: rs.append('branch_creation_success_required')
        if branch!=expected_branch: rs.append('branch_name_mismatch')
        if base!=expected_base: rs.append('branch_base_sha_mismatch')
        if head!=expected_base: rs.append('created_branch_head_must_equal_prepared_base')
        if len(head)!=40: rs.append('head_sha_required')
        if o.get('files_modified') is not False: rs.append('files_modified_must_be_false')
        if o.get('commits_created') is not False: rs.append('commits_created_must_be_false')
        rs=tuple(dict.fromkeys(rs))
        if rs: raise RepositoryActionReceiptError('|'.join(rs))
        identity={'preparation_fingerprint':p['next_step_preparation_fingerprint'],'branch_name':branch,'base_sha':base,'head_sha':head,'action':action}
        r={'schema_version':1,'component_version':str(component_version),'source':'safe_next_step_preparation',
           'next_step_preparation_fingerprint':p['next_step_preparation_fingerprint'],
           'baseline_selection_fingerprint':p['baseline_selection_fingerprint'],
           'selected_parent_sha':p['selected_parent_sha'],'branch_name':branch,'base_sha':base,'head_sha':head,
           'action':action,'success':True,'branch_creation_observed':True,'branch_head_matches_prepared_base':True,
           'files_modified':False,'commits_created':False,'receipt_is_evidence_only':True,
           'dedupe_key':_sha(_c(identity)),'execution_authority':False,'file_modification_authority':False,
           'branch_creation_authority':False,'staging_authority':False,'push_authority':False,'merge_authority':False,
           'promotion_authority':False,'claims_files_modified':False,'claims_commits_created':False}
        r['repository_action_receipt_fingerprint']=_sha(_c(r)); return r

    @staticmethod
    def verify(r):
        r=dict(r or {}); rs=[]; fp=str(r.get('repository_action_receipt_fingerprint') or '')
        m=dict(r); m.pop('repository_action_receipt_fingerprint',None)
        if r.get('schema_version')!=1: rs.append('schema_version')
        if len(fp)!=64: rs.append('repository_action_receipt_fingerprint_missing')
        elif _sha(_c(m))!=fp: rs.append('repository_action_receipt_fingerprint_mismatch')
        for k in ('next_step_preparation_fingerprint','baseline_selection_fingerprint','dedupe_key'):
            if len(str(r.get(k) or ''))!=64: rs.append(k+'_required')
        if r.get('action')!='create_branch': rs.append('action_must_be_create_branch')
        if r.get('success') is not True: rs.append('success_required')
        if r.get('branch_creation_observed') is not True: rs.append('branch_creation_observed_required')
        if r.get('branch_head_matches_prepared_base') is not True: rs.append('branch_head_match_required')
        if r.get('base_sha')!=r.get('head_sha') or r.get('head_sha')!=r.get('selected_parent_sha'): rs.append('branch_sha_lineage_mismatch')
        if r.get('files_modified') is not False: rs.append('files_modified_must_be_false')
        if r.get('commits_created') is not False: rs.append('commits_created_must_be_false')
        if r.get('receipt_is_evidence_only') is not True: rs.append('receipt_must_be_evidence_only')
        for k in ('execution_authority','file_modification_authority','branch_creation_authority','staging_authority','push_authority','merge_authority','promotion_authority','claims_files_modified','claims_commits_created'):
            if r.get(k) is not False: rs.append(k+'_must_be_false')
        return Verification(not rs,tuple(dict.fromkeys(rs)))