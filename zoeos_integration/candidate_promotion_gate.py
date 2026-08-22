from __future__ import annotations
from dataclasses import dataclass,asdict
import hashlib,json
class CandidatePromotionGateError(ValueError): pass
@dataclass(frozen=True)
class Verification:
    ok:bool
    reasons:tuple[str,...]=()
    def to_dict(self): return asdict(self)
def _c(v): return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def _h(v): return hashlib.sha256(v).hexdigest()
class CandidatePromotionGate:
    TERMINAL_NON_SUCCESS={"failure","cancelled","timed_out","neutral","skipped","action_required","stale"}
    def build(self,*,verified_parent_sha,candidate_sha,candidate_branch,validation_status,validation_conclusion,validation_run=0,validation_number=0,component_version):
        r=[]; parent=str(verified_parent_sha or '').strip(); cand=str(candidate_sha or '').strip(); branch=str(candidate_branch or '').strip(); status=str(validation_status or '').strip(); conclusion=str(validation_conclusion or '').strip(); run=int(validation_run or 0); num=int(validation_number or 0)
        if len(parent)!=40:r.append('verified_parent_sha_required')
        if len(cand)!=40:r.append('candidate_sha_required')
        if cand==parent and cand:r.append('candidate_must_differ_from_parent')
        if not branch:r.append('candidate_branch_required')
        if status not in {'missing','queued','in_progress','completed'}:r.append('invalid_validation_status')
        if status=='completed':
            if conclusion not in {'success'}|self.TERMINAL_NON_SUCCESS:r.append('invalid_validation_conclusion')
            if run<=0:r.append('validation_run_required_for_completed')
            if num<=0:r.append('validation_number_required_for_completed')
        else:
            if conclusion:r.append('noncompleted_validation_must_not_have_conclusion')
            if run<0 or num<0:r.append('validation_ids_must_not_be_negative')
        if not str(component_version or '').strip():r.append('component_version_required')
        r=tuple(dict.fromkeys(r))
        if r: raise CandidatePromotionGateError('|'.join(r))
        promotable=status=='completed' and conclusion=='success'
        if promotable: hold=''; action='eligible_for_verified_parent_selection'
        elif status=='missing': hold='repository_validation_not_observed'; action='wait_for_exact_candidate_validation'
        elif status in {'queued','in_progress'}: hold='repository_validation_incomplete'; action='wait_for_exact_candidate_validation'
        else: hold='repository_validation_not_successful'; action='quarantine_or_repair_candidate'
        ident={'verified_parent_sha':parent,'candidate_sha':cand,'candidate_branch':branch,'validation_status':status,'validation_conclusion':conclusion,'validation_run':run,'validation_number':num}
        g={'schema_version':1,'component_version':str(component_version),'decision_kind':'candidate_promotion_gate','verified_parent_sha':parent,'candidate_sha':cand,'candidate_branch':branch,'validation_status':status,'validation_conclusion':conclusion,'validation_run':run,'validation_number':num,'candidate_promotable':promotable,'candidate_is_verified_stable':promotable,'hold_reason':hold,'next_safe_action':action,'requires_exact_candidate_success':True,'missing_checks_are_not_success':True,'incomplete_checks_are_not_success':True,'non_success_terminal_checks_are_not_success':True,'decision_advisory_only':True,'evidence_dedupe_key':_h(_c(ident)),'repository_action_performed':False,'execution_authority':False,'file_modification_authority':False,'branch_creation_authority':False,'staging_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,'claims_candidate_promoted':False}
        g['promotion_gate_fingerprint']=_h(_c(g)); return g
    @staticmethod
    def verify(g):
        g=dict(g or {}); r=[]; fp=str(g.get('promotion_gate_fingerprint') or ''); m=dict(g); m.pop('promotion_gate_fingerprint',None)
        if g.get('schema_version')!=1:r.append('schema_version')
        if len(fp)!=64:r.append('promotion_gate_fingerprint_missing')
        elif _h(_c(m))!=fp:r.append('promotion_gate_fingerprint_mismatch')
        parent=str(g.get('verified_parent_sha') or ''); cand=str(g.get('candidate_sha') or '')
        if len(parent)!=40:r.append('verified_parent_sha_required')
        if len(cand)!=40:r.append('candidate_sha_required')
        if cand==parent and cand:r.append('candidate_must_differ_from_parent')
        expected=g.get('validation_status')=='completed' and g.get('validation_conclusion')=='success'
        if g.get('candidate_promotable') is not expected:r.append('candidate_promotable_false_claim')
        if g.get('candidate_is_verified_stable') is not expected:r.append('candidate_stable_false_claim')
        for k in ('requires_exact_candidate_success','missing_checks_are_not_success','incomplete_checks_are_not_success','non_success_terminal_checks_are_not_success','decision_advisory_only'):
            if g.get(k) is not True:r.append(k+'_required')
        if len(str(g.get('evidence_dedupe_key') or ''))!=64:r.append('evidence_dedupe_key_required')
        for k in ('repository_action_performed','execution_authority','file_modification_authority','branch_creation_authority','staging_authority','push_authority','merge_authority','promotion_authority','claims_candidate_promoted'):
            if g.get(k) is not False:r.append(k+'_must_be_false')
        return Verification(not r,tuple(dict.fromkeys(r)))
