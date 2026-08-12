import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_stage_readiness import ProvenanceAwareStageReadinessGate

def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="34836d0fbbe1eb28aa774781ac61cf6b2bd19453"
snapshot={"fingerprint":"a"*64,"files":{"zoeos_integration/x.py":{},"tests/test_x.py":{}},"missing":[]}
provenance={"schema_version":1,"component_version":"0.44.0","baseline_commit":baseline,"proposal_id":"p1","catalog_fingerprint":"b"*64,"recipe_fingerprint":"c"*64,"snapshot_fingerprint":snapshot["fingerprint"],"plan_fingerprint":"d"*64,"touched_files":["zoeos_integration/x.py","tests/test_x.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
provenance["provenance_fingerprint"]=hashlib.sha256(canonical(provenance)).hexdigest()
evidence={"schema_version":1,"system_version":"0.45.0","baseline_commit":baseline,"proposal_id":"p1","snapshot_fingerprint":snapshot["fingerprint"],"plan_fingerprint":"d"*64,"touched_files":["zoeos_integration/x.py","tests/test_x.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"claims_executed":False,"claims_promoted":False,"recipe_provenance_bound":True,"recipe_provenance_fingerprint":provenance["provenance_fingerprint"],"recipe_catalog_fingerprint":"b"*64,"recipe_fingerprint":"c"*64}
evidence["evidence_fingerprint"]=hashlib.sha256(canonical(evidence)).hexdigest()
gate=ProvenanceAwareStageReadinessGate(trusted_test_ids={"compile","smoke"})
d=gate.validate(evidence,current_baseline_commit=baseline,current_snapshot=snapshot,current_recipe_provenance=provenance)
assert d.ready_for_trusted_staging is True and d.recipe_provenance_checked is True and d.execution_authority is False
legacy={k:v for k,v in evidence.items() if not k.startswith("recipe_")}; legacy.pop("evidence_fingerprint"); legacy["evidence_fingerprint"]=hashlib.sha256(canonical(legacy)).hexdigest()
d=gate.validate(legacy,current_baseline_commit=baseline,current_snapshot=snapshot); assert d.ready_for_trusted_staging and not d.recipe_provenance_checked
missing=gate.validate(evidence,current_baseline_commit=baseline,current_snapshot=snapshot); assert not missing.ready_for_trusted_staging and "recipe_provenance:provenance_fingerprint_missing" in missing.reasons
tampered=json.loads(json.dumps(provenance)); tampered["catalog_fingerprint"]="e"*64
bad=gate.validate(evidence,current_baseline_commit=baseline,current_snapshot=snapshot,current_recipe_provenance=tampered); assert "recipe_provenance:provenance_fingerprint_mismatch" in bad.reasons
for field,value,reason in [("baseline_commit","f"*40,"recipe_provenance_baseline_mismatch"),("proposal_id","other","recipe_provenance_proposal_mismatch"),("snapshot_fingerprint","e"*64,"recipe_provenance_snapshot_mismatch"),("plan_fingerprint","f"*64,"recipe_provenance_plan_mismatch"),("catalog_fingerprint","e"*64,"recipe_catalog_fingerprint_mismatch"),("recipe_fingerprint","f"*64,"recipe_fingerprint_mismatch")]:
    changed=json.loads(json.dumps(provenance)); changed[field]=value; changed.pop("provenance_fingerprint"); changed["provenance_fingerprint"]=hashlib.sha256(canonical(changed)).hexdigest()
    x=gate.validate(evidence,current_baseline_commit=baseline,current_snapshot=snapshot,current_recipe_provenance=changed); assert not x.ready_for_trusted_staging and reason in x.reasons
changed=json.loads(json.dumps(provenance)); changed["touched_files"]=["zoeos_integration/x.py"]; changed.pop("provenance_fingerprint"); changed["provenance_fingerprint"]=hashlib.sha256(canonical(changed)).hexdigest(); x=gate.validate(evidence,current_baseline_commit=baseline,current_snapshot=snapshot,current_recipe_provenance=changed); assert "recipe_provenance_files_mismatch" in x.reasons
changed=json.loads(json.dumps(provenance)); changed["required_tests"]=["smoke"]; changed.pop("provenance_fingerprint"); changed["provenance_fingerprint"]=hashlib.sha256(canonical(changed)).hexdigest(); x=gate.validate(evidence,current_baseline_commit=baseline,current_snapshot=snapshot,current_recipe_provenance=changed); assert "recipe_provenance_tests_mismatch" in x.reasons
stale=gate.validate(evidence,current_baseline_commit="0"*40,current_snapshot=snapshot,current_recipe_provenance=provenance); assert "baseline_commit_mismatch" in stale.reasons
print(json.dumps({"bound_lineage_allows_stage_readiness":"pass","legacy_evidence_backward_compatible":"pass","missing_provenance_blocks_bound_evidence":"pass","tampered_provenance_blocks":"pass","baseline_lineage_mismatch_blocks":"pass","proposal_lineage_mismatch_blocks":"pass","snapshot_lineage_mismatch_blocks":"pass","plan_lineage_mismatch_blocks":"pass","catalog_lineage_mismatch_blocks":"pass","recipe_lineage_mismatch_blocks":"pass","file_lineage_mismatch_blocks":"pass","test_lineage_mismatch_blocks":"pass","existing_stage_gate_protection_preserved":"pass","no_execution_authority":"pass"},indent=2))
