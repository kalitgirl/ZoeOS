import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.validation_outcome_journal_ingestion_adapter import (
    ValidationOutcomeJournalIngestionAdapter,
    ValidationOutcomeJournalIngestionAdapterError,
)

def c(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()

def evidence(conclusion="success"):
    return {
        "repository_full_name":"kalitgirl/ZoeOS",
        "workflow_name":"ZoeOS runtime validation",
        "head_sha":"8e3aca7918cd34624cacdf23c18d213902258cce",
        "status":"completed",
        "conclusion":conclusion,
        "run_id":32290859880,
        "run_number":259,
    }

g=ValidationOutcomeJournalIngestionAdapter()

s=g.ingest(
    evidence(),
    from_version="1.21.5.5.19.53",
    to_version="1.21.5.5.19.54",
    confidence_before=0.70,
    component_version="1.21.5.5.19.55.1",
)
assert g.verify(s).ok
assert s["outcome"]=="success"
assert s["confidence_after"]==0.78
assert s["validation_provenance"]["validation_run_number"]==259
assert s["merge_performed"] is False

f=g.ingest(
    evidence("failure"),
    from_version="1.21.5.5.19.53",
    to_version="1.21.5.5.19.54",
    confidence_before=0.70,
    component_version="1.21.5.5.19.55.1",
)
assert g.verify(f).ok
assert f["outcome"]=="failure"
assert f["confidence_after"]==0.55
assert len(f["failed_checks"])==1

s2=g.ingest(
    evidence(),
    from_version="1.21.5.5.19.53",
    to_version="1.21.5.5.19.54",
    confidence_before=0.70,
    component_version="1.21.5.5.19.55.1",
)
assert s2["evolution_journal_fingerprint"]==s["evolution_journal_fingerprint"]

for field,value,needle in [
    ("status","in_progress","validation_not_completed"),
    ("conclusion","cancelled","validation_conclusion_unsupported"),
    ("head_sha","xyz","head_sha_must_be_40_hex"),
    ("run_id",0,"run_id_required"),
]:
    e=evidence()
    e[field]=value
    try:
        g.ingest(
            e,
            from_version="1",
            to_version="2",
            confidence_before=0.5,
            component_version="1.21.5.5.19.55.1",
        )
        raise AssertionError
    except ValidationOutcomeJournalIngestionAdapterError as exc:
        assert needle in str(exc)

changed=dict(s)
changed["confidence_after"]=0.99
assert "evolution_journal_fingerprint_mismatch" in g.verify(changed).reasons

prov=dict(s)
prov["validation_provenance"]=dict(prov["validation_provenance"])
prov["validation_provenance"]["validation_run_number"]=999
prov.pop("evolution_journal_fingerprint")
prov["evolution_journal_fingerprint"]=hashlib.sha256(c(prov)).hexdigest()
assert "validation_provenance_fingerprint_mismatch" in g.verify(prov).reasons

false=dict(s)
false["merge_performed"]=True
false.pop("evolution_journal_fingerprint")
false["evolution_journal_fingerprint"]=hashlib.sha256(c(false)).hexdigest()
assert "merge_performed_must_be_false" in g.verify(false).reasons

print(json.dumps({
    "successful_validation_ingested":"pass",
    "failed_validation_ingested":"pass",
    "confidence_calibration_applied":"pass",
    "run_identity_preserved":"pass",
    "exact_head_provenance_preserved":"pass",
    "deterministic_journal_entry":"pass",
    "unfinished_validation_rejected":"pass",
    "unsupported_conclusion_rejected":"pass",
    "invalid_head_sha_rejected":"pass",
    "invalid_run_identity_rejected":"pass",
    "journal_tamper_detected":"pass",
    "provenance_tamper_detected":"pass",
    "false_merge_claim_rejected":"pass"
},indent=2))
