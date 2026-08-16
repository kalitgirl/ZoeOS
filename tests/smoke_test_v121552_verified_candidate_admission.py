import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_candidate_admission import VerifiedCandidateAdmission,VerifiedCandidateAdmissionError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
PARENT="594299524d739fe8b887b5c2ddf01182f8fcf90a"; CHILD="3cd521b0fcb5fc2e3ae2ac0d79bd55f331f0a82c"
def gate(success=True):
 g={'schema_version':1,'component_version':'1.21.5.5.1','verified_parent_sha':PARENT,'candidate_sha':CHILD,'candidate_branch':'agent/cognitive-v1-21-5-5-1-candidate-promotion-gate','validation_status':'completed' if success else 'missing','validation_conclusion':'success' if success else '','validation_run':31963547994 if success else 0,'validation_number':184 if success else 0,'candidate_promotable':success,'candidate_is_verified_stable':success,'requires_exact_candidate_success':True,'missing_checks_are_not_success':True,'incomplete_checks_are_not_success':True,'non_success_terminal_checks_are_not_success':True,'decision_advisory_only':True,'repository_action_performed':False,'execution_authority':False,'file_modification_authority':False,'branch_creation_authority':False,'staging_authority':False,'push_authority':False,'merge_authority':False,'promotion_authority':False,'claims_candidate_promoted':False}
 g['promotion_gate_fingerprint']=hashlib.sha256(c(g)).hexdigest(); return g
b=VerifiedCandidateAdmission(); a=b.build(gate(),candidate_version='1.21.5.5.1',component_version='1.21.5.5.2')
assert b.verify(a).ok and a['validation_number']==184 and a['eligible_for_lineage_ingestion'] is True and a['lineage_mutation_performed'] is False
a2=b.build(gate(),candidate_version='1.21.5.5.1',component_version='1.21.5.5.2'); assert a2['candidate_admission_fingerprint']==a['candidate_admission_fingerprint']
try: b.build(gate(False),candidate_version='1.21.5.5.1',component_version='1.21.5.5.2'); raise AssertionError
except VerifiedCandidateAdmissionError as e: assert 'candidate_must_be_promotable' in str(e)
bad=gate(); bad['candidate_sha']='9'*40
try: b.build(bad,candidate_version='1.21.5.5.1',component_version='1.21.5.5.2'); raise AssertionError
except VerifiedCandidateAdmissionError as e: assert 'promotion_gate_fingerprint_mismatch' in str(e)
changed=dict(a); changed['candidate_version']='x'; assert 'candidate_admission_fingerprint_mismatch' in b.verify(changed).reasons
mut=dict(a); mut['lineage_mutation_performed']=True; mut.pop('candidate_admission_fingerprint'); mut['candidate_admission_fingerprint']=hashlib.sha256(c(mut)).hexdigest(); assert 'lineage_mutation_performed_must_be_false' in b.verify(mut).reasons
prom=dict(a); prom['claims_candidate_promoted']=True; prom.pop('candidate_admission_fingerprint'); prom['candidate_admission_fingerprint']=hashlib.sha256(c(prom)).hexdigest(); assert 'claims_candidate_promoted_must_be_false' in b.verify(prom).reasons
auth=dict(a); auth['promotion_authority']=True; auth.pop('candidate_admission_fingerprint'); auth['candidate_admission_fingerprint']=hashlib.sha256(c(auth)).hexdigest(); assert 'promotion_authority_must_be_false' in b.verify(auth).reasons
print(json.dumps({'real_ci_success_forms_admission':'pass','admission_is_deterministic':'pass','missing_validation_rejected':'pass','tampered_gate_rejected':'pass','admission_tamper_detected':'pass','false_lineage_mutation_rejected':'pass','false_promotion_claim_rejected':'pass','authority_escalation_rejected':'pass'},indent=2))
