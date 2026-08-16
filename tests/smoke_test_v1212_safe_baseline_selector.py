import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.safe_baseline_selector import SafeBaselineSelector,SafeBaselineSelectorError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
V121="c398a1cf03cdb0eb8f88b1f726471748e47cd1e5"
FAILED="384a95712c80e426e64e1fcf9653e58efb6d8fe6"
V1211="7f462440c61fc00d560dce8176a54ff55acf5bae"
C=[
 {"sha":V121,"branch":"agent/cognitive-v1.21-bounded-change-plan","status":"completed","conclusion":"success","validation_run":31930915634,"validation_number":166},
 {"sha":FAILED,"branch":"agent/cognitive-v1.22-review-bound-change-plan-approval","status":"completed","conclusion":"failure","validation_run":31933223673,"validation_number":167},
 {"sha":V1211,"branch":"agent/cognitive-v1.21.1-failed-candidate-quarantine","status":"completed","conclusion":"success","validation_run":31935594188,"validation_number":168},
]
def q():
 x={"schema_version":1,"component_version":"1.21.1","stable_parent_sha":V1211,
    "candidate_sha":FAILED,"failure_conclusion":"failure","candidate_is_stable":False,
    "candidate_is_quarantined":True,"failed_candidate_may_be_used_as_parent":False}
 x["quarantine_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x

b=SafeBaselineSelector()
kw=dict(current_verified_parent_sha=V1211,current_verified_parent_validation_run=31935594188,
        current_verified_parent_validation_number=168,component_version="1.21.2")

d=b.build(candidates=C,quarantine_records=[q()],**kw)
assert b.verify(d).ok and d["selected_parent_sha"]==V1211
f=[x for x in d["candidate_facts"] if x["sha"]==FAILED][0]
assert f["quarantined"] is True and f["eligible_as_verified_parent"] is False

late=[dict(x) for x in C]; late[1]["validation_number"]=999; late[1]["validation_run"]=99999999999
assert b.build(candidates=late,quarantine_records=[q()],**kw)["selected_parent_sha"]==V1211

progress=C+[{"sha":"9"*40,"branch":"future","status":"in_progress","conclusion":"","validation_run":40000000000,"validation_number":999}]
assert b.build(candidates=progress,quarantine_records=[q()],**kw)["selected_parent_sha"]==V1211

new="8"*40
future=C+[{"sha":new,"branch":"future-success","status":"completed","conclusion":"success","validation_run":40000000001,"validation_number":169}]
assert b.build(candidates=future,quarantine_records=[q()],**kw)["selected_parent_sha"]==new

bad=q(); bad["candidate_is_quarantined"]=False
try: b.build(candidates=C,quarantine_records=[bad],**kw); raise AssertionError
except SafeBaselineSelectorError as e: assert "quarantine_fingerprint_mismatch" in str(e)

try: b.build(candidates=C[:2],quarantine_records=[],**kw); raise AssertionError
except SafeBaselineSelectorError as e: assert "current_verified_parent_missing_success_validation" in str(e)

changed=dict(d); changed["selected_parent_sha"]=FAILED
assert "baseline_selection_fingerprint_mismatch" in b.verify(changed).reasons

badsel=json.loads(json.dumps(d)); badsel["selected_parent_sha"]=FAILED
badsel.pop("baseline_selection_fingerprint"); badsel["baseline_selection_fingerprint"]=hashlib.sha256(c(badsel)).hexdigest()
v=b.verify(badsel)
assert "selected_parent_must_be_successful" in v.reasons and "selected_parent_must_not_be_quarantined" in v.reasons

authority=dict(d); authority["promotion_authority"]=True
authority.pop("baseline_selection_fingerprint"); authority["baseline_selection_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in b.verify(authority).reasons

print(json.dumps({
 "real_v1211_success_is_selected":"pass",
 "real_failed_v122_is_ineligible":"pass",
 "later_failure_cannot_outrank_success":"pass",
 "in_progress_candidate_cannot_win":"pass",
 "newer_completed_success_can_be_selected":"pass",
 "tampered_quarantine_rejected":"pass",
 "current_parent_requires_success_fact":"pass",
 "decision_tamper_detected":"pass",
 "resealed_quarantined_selection_rejected":"pass",
 "promotion_authority_escalation_rejected":"pass"
},indent=2))
