import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.outcome_preflight_provenance import OutcomePreflightProvenance,OutcomePreflightProvenanceError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
d={"outcome_recipe_preflight":True,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"a"*64,
"learned_failure_key":"promotion_release_not_observed","catalog_fingerprint":"b"*64,
"planner":{"recommended":{"proposal_id":"sealed-1","original_learned_proposal_id":"learned-1","reviewed_outcome_binding_applied":True,
"reviewed_outcome_binding_recipe_fingerprint":"a"*64,"reviewed_outcome_binding_failure_key":"promotion_release_not_observed",
"source":"verified_outcome_learning_reviewed_binding","executable":False}},
"recipe":{"proposal_id":"sealed-1","touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"]},
"preflight":{"plan":{"proposal_id":"sealed-1","touched_files":["zoeos_integration/x.py","tests/x.py"],"required_tests":["smoke","compile"]},
"report":{"ready_to_stage":True,"snapshot_fingerprint":"c"*64,"plan_fingerprint":"d"*64}},
"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
b=OutcomePreflightProvenance(); r=b.build(d,component_version="0.69.0"); assert b.verify(r).ok
rev=json.loads(json.dumps(d)); rev["recipe"]["touched_files"].reverse(); rev["recipe"]["required_tests"].reverse(); assert b.build(rev,component_version="0.69.0")==r
for field,val,reason in [("original_learned_proposal_id","other","learned_proposal_lineage_mismatch"),("learned_recipe_fingerprint","e"*64,"learned_recipe_lineage_mismatch"),("learned_failure_key","other","learned_failure_lineage_mismatch")]:
    x=json.loads(json.dumps(d)); x[field]=val
    try:b.build(x,component_version="0.69.0");raise AssertionError
    except OutcomePreflightProvenanceError as e: assert reason in str(e)
x=json.loads(json.dumps(d)); x["preflight"]["plan"]["touched_files"]=["other.py"]
try:b.build(x,component_version="0.69.0");raise AssertionError
except OutcomePreflightProvenanceError as e: assert "recipe_plan_files_mismatch" in str(e)
x=json.loads(json.dumps(d)); x["preflight"]["plan"]["required_tests"]=["smoke"]
try:b.build(x,component_version="0.69.0");raise AssertionError
except OutcomePreflightProvenanceError as e: assert "recipe_plan_tests_mismatch" in str(e)
x=json.loads(json.dumps(d)); x["planner"]["recommended"]["source"]="verified_promotion_outcome_learning"
try:b.build(x,component_version="0.69.0");raise AssertionError
except OutcomePreflightProvenanceError as e: assert "reviewed_outcome_binding_source_required" in str(e)
x=json.loads(json.dumps(d)); x["recipe"]["touched_files"]=["../outside.py"]
try:b.build(x,component_version="0.69.0");raise AssertionError
except OutcomePreflightProvenanceError as e: assert str(e)=="provenance_path_escape"
tam=dict(r);tam["learned_failure_key"]="evil";assert "provenance_fingerprint_mismatch" in b.verify(tam).reasons
auth=dict(r);auth["merge_authority"]=True;auth.pop("provenance_fingerprint");auth["provenance_fingerprint"]=hashlib.sha256(c(auth)).hexdigest();assert "merge_authority_must_be_false" in b.verify(auth).reasons
print(json.dumps({"causal_provenance_sealed":"pass","canonical_ordering":"pass","learned_lineage_drift_rejected":"pass","file_scope_drift_rejected":"pass","test_scope_drift_rejected":"pass","unreviewed_source_rejected":"pass","path_escape_rejected":"pass","tamper_detected":"pass","authority_escalation_rejected":"pass"},indent=2))
