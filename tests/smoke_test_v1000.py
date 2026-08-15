import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.proof_bound_trusted_staging_request import ProofBoundTrustedStagingRequest as B,ProofBoundTrustedStagingRequestError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def ev():
 e={"schema_version":1,"baseline_commit":"6a3ca594a8d0bf3d1298701dc8efed129b0c9630","proof_bound_preflight_provenance_bound":True,"proof_bound_preflight_provenance_fingerprint":"a"*64,"distinct_recurrence_proof_fingerprint":"b"*64,"distinct_recurrence_provenance_fingerprint":"c"*64,"distinct_recurrence_unique_outcome_count":2,"learned_recipe_fingerprint":"d"*64,"sealed_recipe_proposal_id":"sealed-regression","sealed_recipe_fingerprint":"e"*64,"catalog_fingerprint":"f"*64,"snapshot_fingerprint":"1"*64,"plan_fingerprint":"2"*64,"touched_files":["tests/regression.py","zoeos_integration/target.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"claims_executed":False,"claims_promoted":False}
 e["evidence_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); return e
def dec(e):
 return {"ready_for_trusted_staging":True,"reasons":[],"evidence_fingerprint":e["evidence_fingerprint"],"proof_bound_preflight_provenance_fingerprint":e["proof_bound_preflight_provenance_fingerprint"],"distinct_recurrence_proof_fingerprint":e["distinct_recurrence_proof_fingerprint"],"distinct_recurrence_provenance_fingerprint":e["distinct_recurrence_provenance_fingerprint"],"learned_recipe_fingerprint":e["learned_recipe_fingerprint"],"baseline_commit":e["baseline_commit"],"distinct_recurrence_unique_outcome_count":e["distinct_recurrence_unique_outcome_count"],"touched_files":tuple(sorted(e["touched_files"])),"required_tests":tuple(sorted(e["required_tests"])),"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
b=B(); e=ev(); d=dec(e); r=b.build(d,e,target_branch="agent/cognitive-v1.00-proof-bound-staging",component_version="1.00.0")
assert b.verify(r).ok and r["evidence_fingerprint"]==e["evidence_fingerprint"] and r["proof_bound_preflight_provenance_fingerprint"]=="a"*64 and r["distinct_recurrence_unique_outcome_count"]==2
def reject(mut,needle):
 ee=ev(); dd=dec(ee); mut(dd,ee)
 try: b.build(dd,ee,target_branch="agent/test",component_version="1.00.0"); raise AssertionError("accepted")
 except E as x: assert needle in str(x)
reject(lambda d,e:(d.update({"ready_for_trusted_staging":False,"reasons":["blocked"]})),"stage_readiness_not_passed")
reject(lambda d,e:d.update({"evidence_fingerprint":"9"*64}),"decision_evidence_fingerprint_mismatch")
reject(lambda d,e:d.update({"proof_bound_preflight_provenance_fingerprint":"8"*64}),"decision_proof_bound_preflight_provenance_fingerprint_mismatch")
reject(lambda d,e:d.update({"distinct_recurrence_proof_fingerprint":"7"*64}),"decision_distinct_recurrence_proof_fingerprint_mismatch")
reject(lambda d,e:d.update({"touched_files":("tests/regression.py",)}),"decision_touched_files_mismatch")
reject(lambda d,e:d.update({"required_tests":("smoke",)}),"decision_required_tests_mismatch")
def low(d,e):
 e["distinct_recurrence_unique_outcome_count"]=1; e.pop("evidence_fingerprint"); e["evidence_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); d.update(dec(e))
reject(low,"minimum_distinct_recurrence_required")
def escape(d,e):
 e["touched_files"]=["../outside.py"]; e.pop("evidence_fingerprint"); e["evidence_fingerprint"]=hashlib.sha256(c(e)).hexdigest(); d.update(dec(e))
reject(escape,"staging_request_path_escape")
x=dict(r); x["learned_recipe_fingerprint"]="6"*64; assert "request_fingerprint_mismatch" in b.verify(x).reasons
x=dict(r); x["staging_authority"]=True; x.pop("request_fingerprint"); x["request_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "staging_authority_must_be_false" in b.verify(x).reasons
x=dict(r); x["claims_staged"]=True; x.pop("request_fingerprint"); x["request_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "claims_staged_must_be_false" in b.verify(x).reasons
print(json.dumps({"passing_v099_readiness_creates_request":"pass","readiness_decision_fingerprint_sealed":"pass","v098_evidence_and_v097_provenance_preserved":"pass","recurrence_proof_identity_preserved":"pass","blocked_readiness_rejected":"pass","file_and_test_drift_rejected":"pass","insufficient_recurrence_rejected":"pass","path_escape_rejected":"pass","request_tamper_rejected":"pass","authority_and_false_staging_claims_rejected":"pass"},indent=2))
