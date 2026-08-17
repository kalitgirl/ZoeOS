import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.bounded_recovery_history_selector import BoundedRecoveryHistorySelector,BoundedRecoveryHistorySelectorError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def make_state(tag):
    s={"schema_version":1,"stable_lineage":[{"tag":tag}],"failed_learning":[],"held_candidates":[]}
    s["state_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s
def write_artifact(root,generation,tag,corrupt=False):
    d=root/str(generation); d.mkdir(); path=d/"zoeos_runtime_state.json"
    if corrupt: raw=b"{bad-json}\n"
    else:
        s=make_state(tag)
        a={"schema_version":1,"component_version":"1.21.5.5.9","artifact_kind":"zoeos_runtime_state",
           "state":s,"source_state_fingerprint":s["state_fingerprint"],"atomic_replace_required":True,
           "checksum_verification_required":True,"source_code_mutation_allowed":False,"repository_action_allowed":False}
        raw=(json.dumps(a,sort_keys=True,indent=2)+"\n").encode()
    path.write_bytes(raw)
    return {"generation":generation,"path":str(path),"expected_sha256":hashlib.sha256(raw).hexdigest()}
selector=BoundedRecoveryHistorySelector(max_candidates=8)
with tempfile.TemporaryDirectory() as td:
    root=Path(td); h=[write_artifact(root,1,"old"),write_artifact(root,2,"new")]
    d=selector.select(h,component_version="1.21.5.5.11")
    assert selector.verify(d).ok and d["selected_generation"]==2 and d["rejected_candidate_count"]==0
with tempfile.TemporaryDirectory() as td:
    root=Path(td); h=[write_artifact(root,1,"good"),write_artifact(root,2,"bad",True)]
    d=selector.select(h,component_version="1.21.5.5.11")
    assert d["selected_generation"]==1 and "state_artifact_json_invalid" in d["rejected_candidates"][0]["reasons"]
with tempfile.TemporaryDirectory() as td:
    root=Path(td); a=write_artifact(root,1,"good"); b=write_artifact(root,2,"new"); b["expected_sha256"]="0"*64
    d=selector.select([a,b],component_version="1.21.5.5.11")
    assert d["selected_generation"]==1 and "state_artifact_checksum_mismatch" in d["rejected_candidates"][0]["reasons"]
with tempfile.TemporaryDirectory() as td:
    root=Path(td); a=write_artifact(root,1,"only")
    d1=selector.select([a],component_version="1.21.5.5.11"); d2=selector.select([a],component_version="1.21.5.5.11")
    assert d1["recovery_selection_fingerprint"]==d2["recovery_selection_fingerprint"]
try: selector.select([],component_version="1.21.5.5.11"); raise AssertionError
except BoundedRecoveryHistorySelectorError as e: assert "history_required" in str(e)
try: selector.select([{"generation":1},{"generation":1}],component_version="1.21.5.5.11"); raise AssertionError
except BoundedRecoveryHistorySelectorError as e: assert "duplicate_generation" in str(e)
with tempfile.TemporaryDirectory() as td:
    root=Path(td); bad=write_artifact(root,1,"bad",True)
    try: selector.select([bad],component_version="1.21.5.5.11"); raise AssertionError
    except BoundedRecoveryHistorySelectorError as e: assert "no_valid_recovery_state" in str(e)
changed=dict(d1); changed["promotion_performed"]=True
assert "recovery_selection_fingerprint_mismatch" in selector.verify(changed).reasons
false=dict(d1); false["promotion_performed"]=True; false.pop("recovery_selection_fingerprint")
false["recovery_selection_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "promotion_performed_must_be_false" in selector.verify(false).reasons
print(json.dumps({
"newest_valid_generation_selected":"pass","corrupt_newest_falls_back_safely":"pass",
"checksum_mismatch_falls_back_safely":"pass","selection_is_deterministic":"pass",
"empty_history_rejected":"pass","duplicate_generation_rejected":"pass",
"all_invalid_history_rejected":"pass","decision_tamper_detected":"pass",
"false_promotion_claim_rejected":"pass"},indent=2))
