import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.recipe_provenance import SealedRecipePreflightProvenance,RecipeProvenanceError
builder=SealedRecipePreflightProvenance()
recipe={"proposal_id":"harden_promotion_promotion_release_not_observed","touched_files":["tests/smoke_test_v0390.py","zoeos_integration/promotion_history_advisor.py"],"required_tests":["compile","smoke"]}
bridge={"catalog_fingerprint":"a"*64,"recipe":recipe,"ready_to_stage":True,"execution_authority":False,"preflight":{"plan":{"proposal_id":recipe["proposal_id"],"touched_files":list(recipe["touched_files"]),"required_tests":list(recipe["required_tests"])},"report":{"ready_to_stage":True,"snapshot_fingerprint":"b"*64,"plan_fingerprint":"c"*64}}}
record=builder.build(bridge,baseline_commit="29fad66f25f99894dd95e9b450e782732ed4489b",component_version="0.44.0")
assert builder.verify(record).ok and len(record["recipe_fingerprint"])==64 and len(record["provenance_fingerprint"])==64 and record["merge_authority"] is False
reordered=json.loads(json.dumps(bridge)); reordered["recipe"]["touched_files"].reverse(); reordered["recipe"]["required_tests"].reverse(); reordered["preflight"]["plan"]["touched_files"]=list(reordered["recipe"]["touched_files"]); reordered["preflight"]["plan"]["required_tests"]=list(reordered["recipe"]["required_tests"])
assert builder.build(reordered,baseline_commit="29fad66f25f99894dd95e9b450e782732ed4489b",component_version="0.44.0")==record
for mut,reason in [(lambda b:b["preflight"]["plan"].update(touched_files=["zoeos_integration/other.py"]),"recipe_plan_files_mismatch"),(lambda b:b["preflight"]["plan"].update(required_tests=["smoke"]),"recipe_plan_tests_mismatch"),(lambda b:b["preflight"]["plan"].update(proposal_id="other"),"recipe_plan_proposal_mismatch"),(lambda b:b.update(ready_to_stage=False),"preflight_not_ready")]:
    bad=json.loads(json.dumps(bridge)); mut(bad)
    try: builder.build(bad,baseline_commit="x",component_version="0.44.0"); raise AssertionError
    except RecipeProvenanceError as e: assert reason in str(e)
bad=json.loads(json.dumps(bridge)); bad["recipe"]["touched_files"]=["../outside.py"]
try: builder.build(bad,baseline_commit="x",component_version="0.44.0"); raise AssertionError
except RecipeProvenanceError as e: assert str(e)=="recipe_path_escape"
tampered=dict(record); tampered["baseline_commit"]="evil"; assert "provenance_fingerprint_mismatch" in builder.verify(tampered).reasons
authority=dict(record); authority["merge_authority"]=True; material=dict(authority); material.pop("provenance_fingerprint"); authority["provenance_fingerprint"]=hashlib.sha256(json.dumps(material,sort_keys=True,separators=(",",":")).encode()).hexdigest(); assert "merge_authority_must_be_false" in builder.verify(authority).reasons
path=Path(tempfile.mkdtemp())/"provenance"/"RECIPE_PREFLIGHT_PROVENANCE.json"; builder.write(record,path); assert json.loads(path.read_text())==record and not path.with_suffix(".json.tmp").exists()
raw=json.dumps(record); assert "file_contents" not in raw and "commands" not in raw
print(json.dumps({"successful_bridge_result_sealed":"pass","recipe_lineage_fingerprinted":"pass","deterministic_ordering":"pass","recipe_plan_file_mismatch_rejected":"pass","recipe_plan_test_mismatch_rejected":"pass","recipe_plan_proposal_mismatch_rejected":"pass","not_ready_preflight_rejected":"pass","path_escape_rejected":"pass","tamper_detected":"pass","authority_escalation_rejected":"pass","atomic_write":"pass","metadata_only_record":"pass"},indent=2))
