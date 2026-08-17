import hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.verified_state_artifact_recovery import VerifiedStateArtifactRecovery,VerifiedStateArtifactRecoveryError

def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def state():
    s={"schema_version":1,"stable_lineage":[{"candidate_sha":"9"*40}],
       "failed_learning":[{"candidate_sha":"8"*40}],"held_candidates":[{"candidate_sha":"7"*40}]}
    s["state_fingerprint"]=hashlib.sha256(c(s)).hexdigest(); return s
def artifact_bytes(s=None, source_fp=None):
    s=s or state()
    artifact={"schema_version":1,"component_version":"1.21.5.5.9","artifact_kind":"zoeos_runtime_state",
              "state":s,"source_state_fingerprint":source_fp or s["state_fingerprint"],
              "atomic_replace_required":True,"checksum_verification_required":True,
              "source_code_mutation_allowed":False,"repository_action_allowed":False}
    return (json.dumps(artifact,sort_keys=True,indent=2)+"\n").encode()

loader=VerifiedStateArtifactRecovery()
with tempfile.TemporaryDirectory() as td:
    path=Path(td)/"zoeos_runtime_state.json"; raw=artifact_bytes(); path.write_bytes(raw)
    sha=hashlib.sha256(raw).hexdigest()
    restored,receipt=loader.load(path,expected_sha256=sha,component_version="1.21.5.5.10")
    assert restored==state() and loader.verify_receipt(receipt).ok
    assert receipt["file_mutation_performed"] is False and receipt["repository_action_performed"] is False

with tempfile.TemporaryDirectory() as td:
    path=Path(td)/"zoeos_runtime_state.json"; raw=artifact_bytes(); path.write_bytes(raw)
    try: loader.load(path,expected_sha256="0"*64,component_version="1.21.5.5.10"); raise AssertionError
    except VerifiedStateArtifactRecoveryError as exc: assert "state_artifact_checksum_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    path=Path(td)/"zoeos_runtime_state.json"; raw=b"{not-json}\n"; path.write_bytes(raw)
    try: loader.load(path,expected_sha256=hashlib.sha256(raw).hexdigest(),component_version="1.21.5.5.10"); raise AssertionError
    except VerifiedStateArtifactRecoveryError as exc: assert "state_artifact_json_invalid" in str(exc)

with tempfile.TemporaryDirectory() as td:
    path=Path(td)/"zoeos_runtime_state.json"; s=state(); s["held_candidates"].append({"candidate_sha":"6"*40})
    raw=artifact_bytes(s); path.write_bytes(raw)
    try: loader.load(path,expected_sha256=hashlib.sha256(raw).hexdigest(),component_version="1.21.5.5.10"); raise AssertionError
    except VerifiedStateArtifactRecoveryError as exc: assert "state_fingerprint_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    path=Path(td)/"zoeos_runtime_state.json"; raw=artifact_bytes(source_fp="f"*64); path.write_bytes(raw)
    try: loader.load(path,expected_sha256=hashlib.sha256(raw).hexdigest(),component_version="1.21.5.5.10"); raise AssertionError
    except VerifiedStateArtifactRecoveryError as exc: assert "source_state_fingerprint_mismatch" in str(exc)

with tempfile.TemporaryDirectory() as td:
    path=Path(td)/"wrong.json"; raw=artifact_bytes(); path.write_bytes(raw)
    try: loader.load(path,expected_sha256=hashlib.sha256(raw).hexdigest(),component_version="1.21.5.5.10"); raise AssertionError
    except VerifiedStateArtifactRecoveryError as exc: assert "state_artifact_name_mismatch" in str(exc)

changed=dict(receipt); changed["promotion_performed"]=True
assert "recovery_receipt_fingerprint_mismatch" in loader.verify_receipt(changed).reasons
false_write=dict(receipt); false_write["file_mutation_performed"]=True
false_write.pop("recovery_receipt_fingerprint"); false_write["recovery_receipt_fingerprint"]=hashlib.sha256(c(false_write)).hexdigest()
assert "file_mutation_performed_must_be_false" in loader.verify_receipt(false_write).reasons
promoted=dict(receipt); promoted["promotion_performed"]=True
promoted.pop("recovery_receipt_fingerprint"); promoted["recovery_receipt_fingerprint"]=hashlib.sha256(c(promoted)).hexdigest()
assert "promotion_performed_must_be_false" in loader.verify_receipt(promoted).reasons

print(json.dumps({
"valid_persisted_state_recovers":"pass",
"checksum_mismatch_rejected":"pass",
"invalid_json_rejected":"pass",
"tampered_embedded_state_rejected":"pass",
"source_state_fingerprint_mismatch_rejected":"pass",
"wrong_artifact_name_rejected":"pass",
"receipt_tamper_detected":"pass",
"false_file_mutation_claim_rejected":"pass",
"false_promotion_claim_rejected":"pass"
},indent=2))
