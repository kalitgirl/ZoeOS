import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.learned_preflight_provenance import LearnedPreflightProvenance,LearnedPreflightProvenanceError
b=LearnedPreflightProvenance();fp="a"*64;sid="sealed_recipe";oid="learned_recipe"
r={"learned_recipe_preflight":True,"original_learned_proposal_id":oid,"learned_recipe_fingerprint":fp,"learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"b"*64,"ready_to_stage":True,"execution_authority":False,"recipe":{"proposal_id":sid,"touched_files":["tests/x.py"],"required_tests":["smoke"]},"planner":{"recommended":{"proposal_id":sid,"original_learned_proposal_id":oid,"reviewed_binding_applied":True,"reviewed_binding_recipe_fingerprint":fp,"reviewed_binding_failure_key":"promotion_release_not_observed","executable":False}},"preflight":{"plan":{"proposal_id":sid,"touched_files":["tests/x.py"],"required_tests":["smoke"]},"report":{"ready_to_stage":True,"snapshot_fingerprint":"c"*64,"plan_fingerprint":"d"*64}}}
record=b.build(r,baseline_commit="ef1a3ca428fe648a471a889150ddd8a3543ab90e",component_version="0.57.0")
assert b.verify(record).ok
bad=json.loads(json.dumps(r));bad["learned_failure_key"]="other"
try:b.build(bad,baseline_commit="ef1a3ca428fe648a471a889150ddd8a3543ab90e",component_version="0.57.0");raise AssertionError
except LearnedPreflightProvenanceError as e:assert "learned_failure_lineage_mismatch" in str(e)
bad=json.loads(json.dumps(r));bad["preflight"]["plan"]["required_tests"]=["compile"]
try:b.build(bad,baseline_commit="ef1a3ca428fe648a471a889150ddd8a3543ab90e",component_version="0.57.0");raise AssertionError
except LearnedPreflightProvenanceError as e:assert "recipe_plan_tests_mismatch" in str(e)
print(json.dumps({"seal":"pass","lineage_drift":"pass","scope_mismatch":"pass"}))
