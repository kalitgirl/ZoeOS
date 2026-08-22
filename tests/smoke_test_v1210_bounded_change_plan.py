import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.bounded_change_plan import BoundedChangePlan as B,BoundedChangePlanError as E
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def binding(decision="approved"):
 b={"schema_version":1,"component_version":"1.20.0","approved_candidate_files":[".github/workflows/zoeos-runtime-validation.yml","tests/test_smoke_regression.py"],"approved_required_test_ids":["compile","smoke"],"decision":decision,"approved_for_change_plan_preparation":decision=="approved","scope_is_frozen":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}; b["scope_review_fingerprint"]=hashlib.sha256(c(b)).hexdigest(); return b
I=[{"path":".github/workflows/zoeos-runtime-validation.yml","intent":"Describe the smallest compatible validation-path correction."},{"path":"tests/test_smoke_regression.py","intent":"Describe the smallest compatibility-preserving smoke-test adjustment."}]
b=B(); p=b.build(binding(),file_intents=I,component_version="1.21.0"); assert b.verify(p).ok
assert p["frozen_candidate_files"]==binding()["approved_candidate_files"] and p["required_test_ids"]==["compile","smoke"]
assert b.build(binding(),file_intents=I,component_version="1.21.0")["change_plan_fingerprint"]==p["change_plan_fingerprint"]
for fn,needle in [
 (lambda: b.build(binding("rejected"),file_intents=I,component_version="1.21.0"),"scope_review_decision_must_be_approved"),
 (lambda: b.build(binding(),file_intents=I+[{"path":"foo.py","intent":"Inspect"}],component_version="1.21.0"),"file_outside_frozen_scope:foo.py"),
 (lambda: b.build(binding(),file_intents=I[:1],component_version="1.21.0"),"missing_file_intent:tests/test_smoke_regression.py"),
 (lambda: b.build(binding(),file_intents=[{"path":"../x","intent":"Inspect"}],component_version="1.21.0"),"change_plan_path_escape"),
 (lambda: b.build(binding(),file_intents=[I[0],{"path":"tests/test_smoke_regression.py","intent":"Run `pytest -q`"}],component_version="1.21.0"),"unsafe_file_intent:tests/test_smoke_regression.py")]:
 try: fn(); raise AssertionError("unsafe accepted")
 except E as e: assert needle in str(e)
t=binding(); t["approved_candidate_files"]=["foo.py"]
try: b.build(t,file_intents=[{"path":"foo.py","intent":"Inspect"}],component_version="1.21.0"); raise AssertionError("tampered binding accepted")
except E as e: assert "scope_review_fingerprint_mismatch" in str(e)
x=dict(p); x["required_test_ids"]=["smoke"]; assert "change_plan_fingerprint_mismatch" in b.verify(x).reasons
x=json.loads(json.dumps(p)); x["frozen_candidate_files"].append("foo.py"); x.pop("change_plan_fingerprint"); x["change_plan_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "file_intents_must_exactly_match_frozen_scope" in b.verify(x).reasons
x=dict(p); x["merge_authority"]=True; x.pop("change_plan_fingerprint"); x["change_plan_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "merge_authority_must_be_false" in b.verify(x).reasons
print(json.dumps({"approved_scope_creates_bounded_change_plan":"pass","change_plan_is_deterministic":"pass","rejected_scope_rejected":"pass","scope_expansion_rejected":"pass","missing_file_intent_rejected":"pass","path_escape_rejected":"pass","command_like_intent_rejected":"pass","tampered_binding_rejected":"pass","plan_scope_drift_rejected":"pass","authority_escalation_rejected":"pass"},indent=2))
