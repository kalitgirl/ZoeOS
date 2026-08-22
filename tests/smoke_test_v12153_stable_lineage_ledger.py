import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.stable_lineage_ledger import (
    StableLineageLedger,
    StableLineageLedgerError,
)

V1215="8c08222639127aceb6c89b830ab7ed71c5166e9d"
FAILED="15f745760e0041d12deed087564123efd24399d4"
V12151="c6ad1c5b83b7c43f985d5d15b505ec701a797d58"

ledger=StableLineageLedger(capacity=8)

root=ledger.record_stable(
    sha=V1215,
    version="1.21.5",
    validation_run=31940734790,
    validation_number=175,
    status="completed",
    conclusion="success",
)
assert root["appended"] is True

failed=ledger.record_failed(
    sha=FAILED,
    validation_run=31943422741,
    validation_number=176,
    failed_step="Run ZoeOS regression smoke tests",
    stable_parent_sha=V1215,
)
assert failed["stable"] is False
assert failed["eligible_as_parent"] is False
assert failed["learning_evidence"] is True

next_stable=ledger.record_stable(
    sha=V12151,
    version="1.21.5.1",
    validation_run=31946380973,
    validation_number=177,
    status="completed",
    conclusion="success",
    parent_sha=V1215,
)
assert next_stable["appended"] is True

snapshot=ledger.snapshot()
assert StableLineageLedger.verify_snapshot(snapshot).ok
assert snapshot["latest_verified_stable_sha"]==V12151
assert snapshot["latest_verified_stable_version"]=="1.21.5.1"
assert snapshot["stable_count"]==2
assert snapshot["failed_count"]==1

replay=ledger.record_failed(
    sha=FAILED,
    validation_run=31943422741,
    validation_number=176,
    failed_step="Run ZoeOS regression smoke tests",
    stable_parent_sha=V1215,
)
assert replay["duplicate"] is True

try:
    ledger.record_stable(
        sha=FAILED,
        version="1.21.6",
        validation_run=31943422741,
        validation_number=176,
        status="completed",
        conclusion="success",
        parent_sha=V1215,
    )
    raise AssertionError("failed candidate promoted")
except StableLineageLedgerError as exc:
    assert "failed_candidate_cannot_be_promoted_here" in str(exc)

try:
    ledger.record_stable(
        sha="9"*40,
        version="future",
        validation_run=1,
        validation_number=178,
        status="completed",
        conclusion="failure",
        parent_sha=V12151,
    )
    raise AssertionError("failure recorded as stable")
except StableLineageLedgerError as exc:
    assert "stable_conclusion_must_be_success" in str(exc)

try:
    ledger.record_stable(
        sha="8"*40,
        version="future",
        validation_run=2,
        validation_number=178,
        status="completed",
        conclusion="success",
        parent_sha="7"*40,
    )
    raise AssertionError("unknown parent accepted")
except StableLineageLedgerError as exc:
    assert "parent_must_already_be_stable" in str(exc)

changed=dict(snapshot)
changed["latest_verified_stable_sha"]=FAILED
assert "lineage_snapshot_fingerprint_mismatch" in StableLineageLedger.verify_snapshot(changed).reasons

import hashlib
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
bad=json.loads(json.dumps(snapshot))
bad["stable_nodes"].append(dict(bad["failed_candidates"][0]))
bad.pop("lineage_snapshot_fingerprint")
bad["lineage_snapshot_fingerprint"]=hashlib.sha256(c(bad)).hexdigest()
assert "stable_failed_overlap" in StableLineageLedger.verify_snapshot(bad).reasons

authority=dict(snapshot)
authority["promotion_authority"]=True
authority.pop("lineage_snapshot_fingerprint")
authority["lineage_snapshot_fingerprint"]=hashlib.sha256(c(authority)).hexdigest()
assert "promotion_authority_must_be_false" in StableLineageLedger.verify_snapshot(authority).reasons

print(json.dumps({
    "real_v1215_stable_recorded":"pass",
    "real_failed_v1216_learning_only":"pass",
    "real_v12151_stable_recorded":"pass",
    "latest_verified_stable_is_correct":"pass",
    "failed_replay_is_idempotent":"pass",
    "failed_candidate_promotion_blocked":"pass",
    "failure_cannot_be_recorded_as_stable":"pass",
    "unknown_parent_rejected":"pass",
    "snapshot_tamper_and_overlap_detected":"pass",
    "authority_escalation_rejected":"pass"
},indent=2))
