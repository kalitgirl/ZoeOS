import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.atomic_state_artifact_persistence import AtomicStateArtifactPersistence,AtomicStateArtifactPersistenceError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def state():
    s={"schema_version":1,"stable_lineage":[{"candidate_sha":"9"*40}],
       "failed_learning":[{"candidate_sha":"8"*40}],"held_candidates":[{"candidate_sha":"7"*40}]}
    s["state_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s

p=AtomicStateArtifactPersistence()
with tempfile.TemporaryDirectory() as td:
    receipt=p.persist(state(),Path(td)/"zoe-state",component_version="1.21.5.5.9")
    assert p.verify_receipt(receipt).ok
    target=Path(receipt["state_artifact_path"])
    raw=target.read_bytes()
    assert target.name=="zoeos_runtime_state.json"
    assert hashlib.sha256(raw).hexdigest()==receipt["persisted_sha256"]
    parsed=json.loads(raw.decode())
    assert parsed["source_state_fingerprint"]==state()["state_fingerprint"]
    assert not list(target.parent.glob("*.tmp"))

bad=state(); bad["held_candidates"].append({"candidate_sha":"6"*40})
with tempfile.TemporaryDirectory() as td:
    try:
        p.persist(bad,Path(td)/"zoe-state",component_version="1.21.5.5.9"); raise AssertionError
    except AtomicStateArtifactPersistenceError as exc:
        assert "state_fingerprint_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    try:
        p.persist(state(),Path(td)/"zoeos_integration",component_version="1.21.5.5.9"); raise AssertionError
    except AtomicStateArtifactPersistenceError as exc:
        assert "state_directory_must_be_dedicated" in str(exc)

with tempfile.TemporaryDirectory() as td:
    root=Path(td)/"state"
    r1=p.persist(state(),root,component_version="1.21.5.5.9")
    changed=state(); changed["stable_lineage"].append({"candidate_sha":"5"*40})
    m=dict(changed); m.pop("state_fingerprint")
    changed["state_fingerprint"]=hashlib.sha256(c(m)).hexdigest()
    r2=p.persist(changed,root,component_version="1.21.5.5.9")
    assert r1["persisted_sha256"]!=r2["persisted_sha256"]
    assert json.loads((root/"zoeos_runtime_state.json").read_text())["source_state_fingerprint"]==changed["state_fingerprint"]

changed_receipt=dict(receipt); changed_receipt["push_performed"]=True
assert "persistence_receipt_fingerprint_mismatch" in p.verify_receipt(changed_receipt).reasons

false_action=dict(receipt); false_action["repository_action_performed"]=True
false_action.pop("persistence_receipt_fingerprint")
false_action["persistence_receipt_fingerprint"]=hashlib.sha256(c(false_action)).hexdigest()
assert "repository_action_performed_must_be_false" in p.verify_receipt(false_action).reasons

promoted=dict(receipt); promoted["promotion_performed"]=True
promoted.pop("persistence_receipt_fingerprint")
promoted["persistence_receipt_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in p.verify_receipt(promoted).reasons

print(json.dumps({
"valid_state_persists_atomically":"pass",
"persisted_checksum_matches_readback":"pass",
"temporary_file_is_cleaned":"pass",
"tampered_state_rejected":"pass",
"source_directory_guard_rejects_unsafe_target":"pass",
"atomic_replacement_preserves_valid_state_artifact":"pass",
"receipt_tamper_detected":"pass",
"false_repository_action_rejected":"pass",
"false_promotion_claim_rejected":"pass"
},indent=2))
