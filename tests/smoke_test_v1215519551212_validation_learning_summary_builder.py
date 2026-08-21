import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zoeos_integration.validation_learning_summary_builder import ValidationLearningSummaryBuilder, ValidationLearningSummaryBuilderError

def c(v): return json.dumps(v, sort_keys=True, separators=(",", ":")).encode()
def rec(status, n):
    x={"schema_version":1,"component_version":"12.11","record_kind":"zoeos_validation_outcome_learning_record","source_context_bound_validation_fingerprint":str(n)*64,"candidate_id":f"c{n}","head_sha":"a"*40,"current_branch":"agent/evolution","status":status,"executed_tests":["smoke"],"test_evidence_fingerprint":"e"*64,"reusable_lessons":["require tests", "prefer reversible changes" if n==1 else "capture failure evidence"],"failure_reasons":[] if status=="success" else ["integrity mismatch"],"success_count_delta":1 if status=="success" else 0,"failure_count_delta":1 if status=="failure" else 0,"learning_only":True,"execution_authorized":False,"code_modified":False,"repository_action_performed":False,"network_action_performed":False,"project_command_executed":False}
    x["validation_outcome_learning_fingerprint"]=hashlib.sha256(c(x)).hexdigest(); return x

g=ValidationLearningSummaryBuilder(); rows=[rec("success",1), rec("failure",2)]
s=g.build(rows, component_version="1.21.5.5.19.55.12.12")
assert g.verify(s).ok
assert s["entry_count"]==2 and s["success_count"]==1 and s["failure_count"]==1
assert s["reusable_rules"]==["capture failure evidence","prefer reversible changes","require tests"]
assert g.build(rows, component_version="1.21.5.5.19.55.12.12")["learning_summary_fingerprint"]==s["learning_summary_fingerprint"]
try:
    g.build([rows[0], rows[0]], component_version="1.21.5.5.19.55.12.12"); raise AssertionError
except ValidationLearningSummaryBuilderError as e: assert "duplicate_learning_fingerprint" in str(e)
bad=dict(rows[0]); bad["candidate_id"]="tampered"
try:
    g.build([bad], component_version="1.21.5.5.19.55.12.12"); raise AssertionError
except ValidationLearningSummaryBuilderError as e: assert "learning_record_not_verified" in str(e)
bad_delta=rec("success",3); bad_delta["success_count_delta"]=0; bad_delta["validation_outcome_learning_fingerprint"]=hashlib.sha256(c({k:v for k,v in bad_delta.items() if k!="validation_outcome_learning_fingerprint"})).hexdigest()
try:
    g.build([bad_delta], component_version="1.21.5.5.19.55.12.12"); raise AssertionError
except ValidationLearningSummaryBuilderError as e: assert "learning_count_deltas_inconsistent" in str(e)
tam=dict(s); tam["failure_count"]=9
assert "learning_summary_fingerprint_mismatch" in g.verify(tam).reasons
assert "summary_counts_inconsistent" in g.verify(tam).reasons
print(json.dumps({"verified_records_aggregated":"pass","counts_aggregated":"pass","rules_deduplicated":"pass","deterministic_summary":"pass","duplicate_record_rejected":"pass","tampered_record_rejected":"pass","inconsistent_deltas_rejected":"pass","summary_tamper_detected":"pass"}, indent=2))
