import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.provenance_staging_request import ProvenanceAwareTrustedStagingRequest,ProvenanceStagingRequestError

def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
baseline="878f15784fd81e7a7284e458f9ad6d64e525af52"
e={"schema_version":1,"system_version":"0.45.0","baseline_commit":baseline,"proposal_id":"p1","snapshot_fingerprint":"a"*64,"plan_fingerprint":"b"*64,"touched_files":["zoeos_integration/x.py","tests/x.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"claims_executed":False,"claims_promoted":False,"recipe_provenance_bound":True,"recipe_provenance_fingerprint":"c"*64,"recipe_catalog_fingerprint":"d"*64,"recipe_fingerprint":"e"*64}
e["evidence_fingerprint"]=hashlib.sha256(canonical(e)).hexdigest()
base={"ready_for_trusted_staging":True,"reasons":[],"evidence_fingerprint":e["evidence_fingerprint"],"baseline_commit":baseline,"snapshot_fingerprint":e["snapshot_fingerprint"],"touched_files":tuple(e["touched_files"]),"required_tests":tuple(e["required_tests"]),"execution_authority":False}
d={"ready_for_trusted_staging":True,"reasons":[],"base_gate":base,"recipe_provenance_checked":True,"recipe_provenance_fingerprint":e["recipe_provenance_fingerprint"],"catalog_fingerprint":e["recipe_catalog_fingerprint"],"recipe_fingerprint":e["recipe_fingerprint"],"execution_authority":False}
builder=ProvenanceAwareTrustedStagingRequest(trusted_test_ids={"compile","smoke"})
r=builder.build(d,e,target_branch="feature/cognitive-v0.47",component_version="0.47.0")
assert builder.verify(r).ok and r["recipe_provenance_bound"] is True and r["provenance_stage_readiness_checked"] is True and r["execution_authority"] is False
legacy={k:v for k,v in e.items() if not k.startswith("recipe_")}; legacy.pop("evidence_fingerprint"); legacy["evidence_fingerprint"]=hashlib.sha256(canonical(legacy)).hexdigest(); lb=dict(base); lb["evidence_fingerprint"]=legacy["evidence_fingerprint"]
ld={"ready_for_trusted_staging":True,"reasons":[],"base_gate":lb,"recipe_provenance_checked":False,"execution_authority":False}
lr=builder.build(ld,legacy,target_branch="feature/legacy",component_version="0.47.0")
assert "recipe_provenance_bound" not in lr and "provenance_stage_readiness_checked" not in lr and builder.verify(lr).ok
bad=dict(d); bad["recipe_provenance_checked"]=False
try: builder.build(bad,e,target_branch="feature/x",component_version="0.47.0"); raise AssertionError
except ProvenanceStagingRequestError as x: assert "recipe_provenance_not_checked" in str(x)
for key,val,reason in (("recipe_provenance_fingerprint","f"*64,"recipe_provenance_fingerprint_mismatch"),("catalog_fingerprint","f"*64,"catalog_fingerprint_mismatch"),("recipe_fingerprint","f"*64,"recipe_fingerprint_mismatch")):
    x=dict(d); x[key]=val
    try: builder.build(x,e,target_branch="feature/x",component_version="0.47.0"); raise AssertionError
    except ProvenanceStagingRequestError as err: assert reason in str(err)
x=dict(d); x["base_gate"]=dict(base); x["base_gate"]["ready_for_trusted_staging"]=False
try: builder.build(x,e,target_branch="feature/x",component_version="0.47.0"); raise AssertionError
except ProvenanceStagingRequestError as err: assert str(err)=="base_stage_readiness_not_passed"
t=dict(r); t["recipe_fingerprint"]="0"*64; assert "request_fingerprint_mismatch" in builder.verify(t).reasons
f=dict(r); f["provenance_stage_readiness_checked"]=False; f.pop("request_fingerprint"); f["request_fingerprint"]=hashlib.sha256(canonical(f)).hexdigest(); assert "provenance_stage_readiness_checked_required" in builder.verify(f).reasons
fl=dict(lr); fl["provenance_stage_readiness_checked"]=True; fl.pop("request_fingerprint"); fl["request_fingerprint"]=hashlib.sha256(canonical(fl)).hexdigest(); assert "false_provenance_stage_readiness_claim" in builder.verify(fl).reasons
print(json.dumps({"bound_lineage_carried_forward":"pass","legacy_behavior_preserved":"pass","missing_provenance_check_rejected":"pass","provenance_fingerprint_mismatch_rejected":"pass","catalog_fingerprint_mismatch_rejected":"pass","recipe_fingerprint_mismatch_rejected":"pass","base_stage_gate_authority_preserved":"pass","extended_request_tamper_detected":"pass","false_bound_check_claim_rejected":"pass","false_unbound_check_claim_rejected":"pass","no_execution_authority":"pass"},indent=2))
