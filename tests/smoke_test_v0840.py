import hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.distinct_recurrence_change_evidence import DistinctRecurrenceChangeEvidence,DistinctRecurrenceChangeEvidenceError
def c(v): return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
p={"schema_version":1,"component_version":"0.83.0","dedupe_contract":"outcome_fingerprint","minimum_distinct_outcomes":2,"distinct_outcome_count":2,"source_outcome_fingerprints":["1"*64,"2"*64],"source_learning_record_hashes":["3"*64,"4"*64],"learning_ledger_tip_hash":"5"*64,"original_learned_proposal_id":"learned-1","learned_recipe_fingerprint":"6"*64,"learned_failure_key":"promotion_release_not_observed","sealed_recipe_proposal_id":"sealed-1","sealed_recipe_fingerprint":"7"*64,"snapshot_fingerprint":"8"*64,"plan_fingerprint":"9"*64,"touched_files":["tests/x.py","zoeos_integration/x.py"],"required_tests":["compile","smoke"],"preflight_ready_to_stage":True,"execution_authority":False,"staging_authority":False,"push_authority":False,"merge_authority":False,"promotion_authority":False}
p["provenance_fingerprint"]=hashlib.sha256(c(p)).hexdigest(); b=DistinctRecurrenceChangeEvidence(); e=b.build(p,baseline_commit="09ebf466ecd650e28f907480b9f365906640ea12",system_version="0.84.0")
assert b.verify(e).ok and e["source_outcome_fingerprints"]==["1"*64,"2"*64] and e["execution_authority"] is False
x=json.loads(json.dumps(p)); x["source_outcome_fingerprints"]=["1"*64,"1"*64]; x.pop("provenance_fingerprint"); x["provenance_fingerprint"]=hashlib.sha256(c(x)).hexdigest()
try:b.build(x,baseline_commit="x",system_version="0.84.0");raise AssertionError
except DistinctRecurrenceChangeEvidenceError as ex: assert "duplicate_source_outcome_fingerprint" in str(ex)
x=json.loads(json.dumps(p)); x["source_outcome_fingerprints"]=["1"*64]; x["source_learning_record_hashes"]=["3"*64]; x["distinct_outcome_count"]=1; x.pop("provenance_fingerprint"); x["provenance_fingerprint"]=hashlib.sha256(c(x)).hexdigest()
try:b.build(x,baseline_commit="x",system_version="0.84.0");raise AssertionError
except DistinctRecurrenceChangeEvidenceError as ex: assert "insufficient_distinct_factual_recurrence" in str(ex)
x=dict(p); x["learned_failure_key"]="evil"
try:b.build(x,baseline_commit="x",system_version="0.84.0");raise AssertionError
except DistinctRecurrenceChangeEvidenceError as ex: assert "provenance_fingerprint_mismatch" in str(ex)
x=json.loads(json.dumps(p)); x["touched_files"]=["../outside.py"]; x.pop("provenance_fingerprint"); x["provenance_fingerprint"]=hashlib.sha256(c(x)).hexdigest()
try:b.build(x,baseline_commit="x",system_version="0.84.0");raise AssertionError
except DistinctRecurrenceChangeEvidenceError as ex: assert str(ex)=="evidence_path_escape"
x=dict(e); x["learned_failure_key"]="evil"; assert "evidence_fingerprint_mismatch" in b.verify(x).reasons
x=dict(e); x["execution_authority"]=True; x.pop("evidence_fingerprint"); x["evidence_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); assert "execution_authority_must_be_false" in b.verify(x).reasons
print(json.dumps({"distinct_recurrence_evidence_created":"pass","provenance_fingerprint_preserved":"pass","duplicate_replay_rejected":"pass","insufficient_recurrence_rejected":"pass","tampered_provenance_rejected":"pass","path_escape_rejected":"pass","outer_evidence_tamper_detected":"pass","authority_escalation_rejected":"pass"},indent=2))
