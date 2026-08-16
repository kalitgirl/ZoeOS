from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
from .candidate_promotion_gate import CandidatePromotionGate
class VerifiedCandidateAdmissionError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class VerifiedCandidateAdmission:
    def build(self,promotion_gate,*,candidate_version,component_version):
        g=dict(promotion_gate or {}); r=list(CandidatePromotionGate.verify(g).reasons); ver=str(candidate_version or '').strip()
        if not ver:r.append('candidate_version_required')
        if not str(component_version or '').strip():r.append('component_version_required')
        if g.get('candidate_promotable') is not True:r.append('candidate_must_be_promotable')
        if g.get('candidate_is_verified_stable') is not True:r.append('candidate_must_be_verified_stable')
        if g.get('validation_status')!='completed':r.append('validation_must_be_completed')
        if g.get('validation_conclusion')!='success':r.append('validation_must_be_success')
        child=str(g.get('candidate_sha') or ''); parent=str(g.get('verified_parent_sha') or '')
        if len(child)!=40:r.append('candidate_sha_required')
        if len(parent)!=40:r.append('verified_parent_sha_required')
        if child==parent and child:r.append('candidate_must_differ_from_parent')
        run=int(g.get('validation_run') or 0); num=int(g.get('validation_number') or 0)
        if run<=0:r.append('validation_run_required')
        if num<=0:r.append('validation_number_required')
        r=tuple(dict.fromkeys(r))
        if r: raise VerifiedCandidateAdmissionError('|'.join(r))
        ident={'promotion_gate_fingerprint':g['promotion_gate_fingerprint'],'candidate_sha':child,'candidate_version':ver,'validation_run':run,'validation_number':num}
        a={'schema_version':1,'component_version':str(component_version),'record_kind':'verified_candidate_admission','source':'candidate_promotion_gate','promotion_gate_fingerprint':g['promotion_gate_fingerprint'],'verified_parent_sha':parent,'candidate_sha':child,'candidate_branch':str(g.get('candidate_branch') or ''),'candidate_version':ver,'validation_status':'completed','validation_conclusion':'success','validation_run':run,'validation_number':num,'eligible_for_lineage_ingestion':True,'lineage_mutation_performed':False,'repository_action_performed':False,'admission_is_evidence_only':True,'dedupe_key':_h(_c(ident)),'execution_authority':False,'file_modification_authority':False,'branch_creation_authority':False,'staging_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,'claims_lineage_modified':False,'claims_candidate_promoted':False}
        a['candidate_admission_fingerprint']=_h(_c(a)); return a
    @staticmethod
    def verify(a):
        a=dict(a or {}); r=[]; fp=str(a.get('candidate_admission_fingerprint') or ''); m=dict(a); m.pop('candidate_admission_fingerprint',None)
        if a.get('schema_version')!=1:r.append('schema_version')
        if len(fp)!=64:r.append('candidate_admission_fingerprint_missing')
        elif _h(_c(m))!=fp:r.append('candidate_admission_fingerprint_mismatch')
        if len(str(a.get('promotion_gate_fingerprint') or ''))!=64:r.append('promotion_gate_fingerprint_required')
        if len(str(a.get('candidate_sha') or ''))!=40:r.append('candidate_sha_required')
        if len(str(a.get('verified_parent_sha') or ''))!=40:r.append('verified_parent_sha_required')
        if a.get('candidate_sha')==a.get('verified_parent_sha'):r.append('candidate_must_differ_from_parent')
        if a.get('validation_status')!='completed':r.append('validation_must_be_completed')
        if a.get('validation_conclusion')!='success':r.append('validation_must_be_success')
        if int(a.get('validation_run') or 0)<=0:r.append('validation_run_required')
        if int(a.get('validation_number') or 0)<=0:r.append('validation_number_required')
        if a.get('eligible_for_lineage_ingestion') is not True:r.append('lineage_ingestion_eligibility_required')
        for k in ('lineage_mutation_performed','repository_action_performed','execution_authority','file_modification_authority','branch_creation_authority','staging_authority','push_authority','merge_authority','promotion_authority','claims_lineage_modified','claims_candidate_promoted'):
            if a.get(k) is not False:r.append(k+'_must_be_false')
        if a.get('admission_is_evidence_only') is not True:r.append('admission_must_be_evidence_only')
        ident={'promotion_gate_fingerprint':a.get('promotion_gate_fingerprint'),'candidate_sha':a.get('candidate_sha'),'candidate_version':a.get('candidate_version'),'validation_run':int(a.get('validation_run') or 0),'validation_number':int(a.get('validation_number') or 0)}
        if len(str(a.get('dedupe_key') or ''))!=64:r.append('dedupe_key_required')
        elif _h(_c(ident))!=a['dedupe_key']:r.append('dedupe_key_mismatch')
        return Verification(not r,tuple(dict.fromkeys(r)))
