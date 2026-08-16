import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.lineage_aware_baseline_adapter import (
    LineageAwareBaselineAdapter,
    LineageAwareBaselineAdapterError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

V1215="8c08222639127aceb6c89b830ab7ed71c5166e9d"
FAILED="15f745760e0041d12deed087564123efd24399d4"
V12151="c6ad1c5b83b7c43f985d5d15b505ec701a797d58"
V12153="df91b92a92dff417203589774ba7bf9046e844b4"

def snapshot():
    s={
        "schema_version":1,
        "capacity":128,
        "stable_count":3,
        "failed_count":1,
        "stable_nodes":[
            {
                "sha":V1215,
                "version":"1.21.5",
                "validation_run":31940734790,
                "validation_number":175,
                "parent_sha":"",
                "status":"completed",
                "conclusion":"success",
                "stable":True,
                "eligible_as_parent":True,
                "stable_node_fingerprint":"1"*64,
            },
            {
                "sha":V12151,
                "version":"1.21.5.1",
                "validation_run":31946380973,
                "validation_number":177,
                "parent_sha":V1215,
                "status":"completed",
                "conclusion":"success",
                "stable":True,
                "eligible_as_parent":True,
                "stable_node_fingerprint":"2"*64,
            },
            {
                "sha":V12153,
                "version":"1.21.5.3",
                "validation_run":31951948701,
                "validation_number":180,
                "parent_sha":V12151,
                "status":"completed",
                "conclusion":"success",
                "stable":True,
                "eligible_as_parent":True,
                "stable_node_fingerprint":"3"*64,
            },
        ],
        "failed_candidates":[
            {
                "sha":FAILED,
                "validation_run":31943422741,
                "validation_number":176,
                "failed_step":"Run ZoeOS regression smoke tests",
                "stable_parent_sha":V1215,
                "conclusion":"failure",
                "stable":False,
                "eligible_as_parent":False,
                "learning_evidence":True,
                "failed_node_fingerprint":"4"*64,
            }
        ],
        "latest_verified_stable_sha":V12153,
        "latest_verified_stable_version":"1.21.5.3",
        "failed_candidates_are_learning_only":True,
        "failed_candidates_are_parent_ineligible":True,
        "execution_authority":False,
        "file_modification_authority":False,
        "push_authority":False,
        "merge_authority":False,
        "promotion_authority":False,
    }
    s["lineage_snapshot_fingerprint"]=hashlib.sha256(c(s)).hexdigest()
    return s

b=LineageAwareBaselineAdapter()
d=b.build(snapshot(),component_version="1.21.5.4")
assert b.verify(d).ok
assert d["selected_parent_sha"]==V12153
assert d["selected_parent_version"]=="1.21.5.3"
assert d["selected_parent_validation_number"]==180
assert FAILED in d["failed_candidate_shas"]
assert d["repository_action_performed"] is False

d2=b.build(snapshot(),component_version="1.21.5.4")
assert d2["baseline_adapter_fingerprint"]==d["baseline_adapter_fingerprint"]

bad=snapshot()
bad["stable_nodes"].append(dict(bad["failed_candidates"][0]))
bad.pop("lineage_snapshot_fingerprint")
bad["lineage_snapshot_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,component_version="1.21.5.4")
    raise AssertionError("stable/failed overlap accepted")
except LineageAwareBaselineAdapterError as exc:
    assert "stable_failed_overlap" in str(exc)

bad=snapshot()
bad["latest_verified_stable_sha"]=FAILED
try:
    b.build(bad,component_version="1.21.5.4")
    raise AssertionError("tampered snapshot accepted")
except LineageAwareBaselineAdapterError as exc:
    assert "lineage_snapshot_fingerprint_mismatch" in str(exc)

bad=snapshot()
bad["stable_nodes"][-1]["conclusion"]="failure"
bad.pop("lineage_snapshot_fingerprint")
bad["lineage_snapshot_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,component_version="1.21.5.4")
    raise AssertionError("failed stable node accepted")
except LineageAwareBaselineAdapterError as exc:
    assert "stable_node_must_be_success" in str(exc)

bad=snapshot()
bad["failed_candidates"][0]["eligible_as_parent"]=True
bad.pop("lineage_snapshot_fingerprint")
bad["lineage_snapshot_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
try:
    b.build(bad,component_version="1.21.5.4")
    raise AssertionError("parent-eligible failed node accepted")
except LineageAwareBaselineAdapterError as exc:
    assert "failed_node_must_be_parent_ineligible" in str(exc)

changed=dict(d)
changed["selected_parent_sha"]=FAILED
assert "baseline_adapter_fingerprint_mismatch" in b.verify(changed).reasons

failed_pick=dict(d)
failed_pick["selected_parent_sha"]=FAILED
failed_pick.pop("baseline_adapter_fingerprint")
failed_pick["baseline_adapter_fingerprint"]=hashlib.sha256(c(failed_pick)).hexdigest()
assert "selected_parent_cannot_be_failed_candidate" in b.verify(failed_pick).reasons

action=dict(d)
action["repository_action_performed"]=True
action.pop("baseline_adapter_fingerprint")
action["baseline_adapter_fingerprint"]=hashlib.sha256(c(action)).hexdigest()
assert "repository_action_performed_must_be_false" in b.verify(action).reasons

authority=dict(d)
authority["promotion_authority"]=True
authority.pop("baseline_adapter_fingerprint")
authority["baseline_adapter_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in b.verify(authority).reasons

print(json.dumps({
    "latest_verified_stable_lineage_node_selected":"pass",
    "failed_candidate_remains_learning_only":"pass",
    "adapter_is_deterministic":"pass",
    "stable_failed_overlap_rejected":"pass",
    "tampered_lineage_snapshot_rejected":"pass",
    "failed_stable_node_rejected":"pass",
    "parent_eligible_failed_node_rejected":"pass",
    "decision_tamper_detected":"pass",
    "resealed_failed_selection_rejected":"pass",
    "repository_action_or_authority_escalation_rejected":"pass"
},indent=2))
