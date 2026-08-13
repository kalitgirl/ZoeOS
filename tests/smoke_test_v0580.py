import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_provenance_evidence import LearnedProvenanceEvidence,LearnedProvenanceEvidenceError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
prov={"schema_version":1,"component_version":"0.57.0","baseline_commit":"verified-head","original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"a"*64,"learned_failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":"sealed-1","catalog_fingerprint":"b"*64,"sealed_recipe_fingerprint":"c"*64,"snapshot_fingerprint":"d"*64,"plan_fingerprint":"e"*64,"touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
prov["provenance_fingerprint"]=hashlib.sha256(c(prov)).hexdigest()
bundle={"snapshot":{"fingerprint":"d"*64},"plan":{"proposal_id":"sealed-1","touched_files":["zoeos_integration/x.py","tests/x.py"],"required_tests":["smoke","compile"]},"report":{"ready_to_stage":True,"snapshot_fingerprint":"d"*64,"plan_fingerprint":"e"*64}}
b=LearnedProvenanceEvidence(); e=b.build(bundle,prov,baseline_commit="776996fd8fb7ee87e2d860b81774223108810542",component_version="0.58.0")
assert b.verify(e).ok and e["execution_authority"] is False
for field,value,reason in [("snapshot_fingerprint","0"*64,"learned_provenance_snapshot_mismatch"),("plan_fingerprint","1"*64,"learned_provenance_plan_mismatch")]:
 bad=json.loads(json.dumps(prov)); bad[field]=value; bad.pop("provenance_fingerprint"); bad["provenance_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
 try: b.build(bundle,bad,baseline_commit="x",component_version="0.58.0"); raise AssertionError
 except LearnedProvenanceEvidenceError as exc: assert reason in str(exc)
bad=json.loads(json.dumps(prov)); bad["touched_files"]=["zoeos_integration/other.py"]; bad.pop("provenance_fingerprint"); bad["provenance_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bundle,bad,baseline_commit="x",component_version="0.58.0"); raise AssertionError
except LearnedProvenanceEvidenceError as exc: assert "learned_provenance_files_mismatch" in str(exc)
bad=json.loads(json.dumps(prov)); bad["required_tests"]=["smoke"]; bad.pop("provenance_fingerprint"); bad["provenance_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bundle,bad,baseline_commit="x",component_version="0.58.0"); raise AssertionError
except LearnedProvenanceEvidenceError as exc: assert "learned_provenance_tests_mismatch" in str(exc)
bad=json.loads(json.dumps(prov)); bad["sealed_recipe_proposal_id"]="other"; bad.pop("provenance_fingerprint"); bad["provenance_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try: b.build(bundle,bad,baseline_commit="x",component_version="0.58.0"); raise AssertionError
except LearnedProvenanceEvidenceError as exc: assert "learned_provenance_proposal_mismatch" in str(exc)
blocked=json.loads(json.dumps(bundle)); blocked["report"]["ready_to_stage"]=False
try: b.build(blocked,prov,baseline_commit="x",component_version="0.58.0"); raise AssertionError
except LearnedProvenanceEvidenceError as exc: assert "preflight_not_ready" in str(exc)
tampered=dict(e); tampered["learned_failure_key"]="evil"; assert "evidence_fingerprint_mismatch" in b.verify(tampered).reasons
authority=dict(e); authority["execution_authority"]=True; authority.pop("evidence_fingerprint"); authority["evidence_fingerprint"]=hashlib.sha256(c(authority)).hexdigest(); assert "execution_authority_must_be_false" in b.verify(authority).reasons
print(json.dumps({"learned_preflight_provenance_bound_to_evidence":"pass","snapshot_mismatch_rejected":"pass","plan_mismatch_rejected":"pass","file_scope_mismatch_rejected":"pass","test_scope_mismatch_rejected":"pass","proposal_mismatch_rejected":"pass","blocked_preflight_rejected":"pass","evidence_tamper_detected":"pass","authority_escalation_rejected":"pass"},indent=2))
