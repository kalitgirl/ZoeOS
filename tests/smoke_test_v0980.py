import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.proof_bound_change_evidence import ProofBoundChangeEvidence,ProofBoundChangeEvidenceError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
p={"schema_version":1,"component_version":"0.97.0","proof_bound_recipe_preflight":True,"distinct_recurrence_proof_fingerprint":"a"*64,"distinct_recurrence_provenance_fingerprint":"b"*64,"distinct_recurrence_unique_outcome_count":2,"learned_recipe_fingerprint":"c"*64,"sealed_recipe_proposal_id":"sealed-regression","sealed_recipe_fingerprint":"d"*64,"catalog_fingerprint":"e"*64,"snapshot_fingerprint":"f"*64,"plan_fingerprint":"1"*64,"touched_files":["tests/regression.py","zoeos_integration/target.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
p["provenance_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); b=ProofBoundChangeEvidence(); e=b.build(p,baseline_commit="6608eb0e2a8f7be321e5893cb5b3630ec4f57acd",system_version="0.98.0")
assert b.verify(e).ok and e["preflight_ready_to_stage"] is True and e["execution_authority"] is False
blocked=dict(p); blocked["preflight_ready_to_stage"]=False; blocked.pop("provenance_fingerprint"); blocked["provenance_fingerprint"]=hashlib.sha256(c(blocked)).hexdigest()
try: b.build(blocked,baseline_commit="x",system_version="0.98.0"); raise AssertionError
except ProofBoundChangeEvidenceError as x: assert "preflight_ready_to_stage_required" in str(x)
tam=dict(p); tam["learned_recipe_fingerprint"]="9"*64
try: b.build(tam,baseline_commit="x",system_version="0.98.0"); raise AssertionError
except ProofBoundChangeEvidenceError as x: assert "provenance_fingerprint_mismatch" in str(x)
missing=dict(p); missing["distinct_recurrence_proof_fingerprint"]=None; missing.pop("provenance_fingerprint"); missing["provenance_fingerprint"]=hashlib.sha256(c(missing)).hexdigest()
try: b.build(missing,baseline_commit="x",system_version="0.98.0"); raise AssertionError
except ProofBoundChangeEvidenceError as x: assert "distinct_recurrence_proof_fingerprint_required" in str(x)
low=dict(p); low["distinct_recurrence_unique_outcome_count"]=1; low.pop("provenance_fingerprint"); low["provenance_fingerprint"]=hashlib.sha256(c(low)).hexdigest()
try: b.build(low,baseline_commit="x",system_version="0.98.0"); raise AssertionError
except ProofBoundChangeEvidenceError as x: assert "minimum_distinct_recurrence_required" in str(x)
path=dict(p); path["touched_files"]=["../outside.py"]; path.pop("provenance_fingerprint"); path["provenance_fingerprint"]=hashlib.sha256(c(path)).hexdigest()
try: b.build(path,baseline_commit="x",system_version="0.98.0"); raise AssertionError
except ProofBoundChangeEvidenceError as x: assert str(x)=="evidence_path_escape"
no=dict(p); no["required_tests"]=[]; no.pop("provenance_fingerprint"); no["provenance_fingerprint"]=hashlib.sha256(c(no)).hexdigest()
try: b.build(no,baseline_commit="x",system_version="0.98.0"); raise AssertionError
except ProofBoundChangeEvidenceError as x: assert "required_tests_required" in str(x)
changed=dict(e); changed["learned_recipe_fingerprint"]="8"*64; assert "evidence_fingerprint_mismatch" in b.verify(changed).reasons
auth=dict(e); auth["execution_authority"]=True; auth.pop("evidence_fingerprint"); auth["evidence_fingerprint"]=hashlib.sha256(c(auth)).hexdigest(); assert "execution_authority_must_be_false" in b.verify(auth).reasons
claim=dict(e); claim["claims_executed"]=True; claim.pop("evidence_fingerprint"); claim["evidence_fingerprint"]=hashlib.sha256(c(claim)).hexdigest(); assert "claims_executed_must_be_false" in b.verify(claim).reasons
print(json.dumps({"proof_bound_change_evidence_created":"pass","provenance_fingerprint_preserved":"pass","blocked_preflight_rejected":"pass","tampered_provenance_rejected":"pass","missing_proof_identity_rejected":"pass","insufficient_recurrence_rejected":"pass","path_escape_rejected":"pass","empty_test_contract_rejected":"pass","outer_evidence_tamper_detected":"pass","authority_and_false_execution_claim_rejected":"pass"},indent=2))
