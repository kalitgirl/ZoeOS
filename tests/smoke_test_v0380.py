import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.promotion_learning import PromotionOutcomeLearningLedger,PromotionLearningIntegrityError
p=Path(tempfile.mkdtemp())/"PROMOTION_LEARNING.jsonl"; l=PromotionOutcomeLearningLedger(p)
ok={"event_type":"trusted_promotion_outcome","outcome":"succeeded","failed_checks":[],"packet_fingerprint":"a"*64,"outcome_fingerprint":"b"*64,"advisory_only":True}
a={"event_type":"trusted_promotion_outcome","outcome":"failed","failed_checks":["promotion_release_not_observed"],"packet_fingerprint":"c"*64,"outcome_fingerprint":"d"*64,"advisory_only":True}
b={"event_type":"trusted_promotion_outcome","outcome":"failed","failed_checks":["promotion_release_not_observed","no_undeclared_files_in_promotion_diff"],"packet_fingerprint":"e"*64,"outcome_fingerprint":"f"*64,"advisory_only":True}
for e in (ok,a,b):l.append_event(e)
assert l.verify_integrity().ok and l.verify_integrity().record_count==3
s=l.summarize(); assert s["outcome_counts"]=={"failed":2,"succeeded":1}
assert l.learning_signals()==[{"kind":"recurring_promotion_blocker","key":"promotion_release_not_observed","count":2,"advisory_only":True}]
raw=p.read_text(); assert all(x not in raw for x in ["promoter_id","artifact_name","artifact_sha256","TOP_SECRET_PROJECT_CONTENT"])
x=dict(ok); x["failed_checks"]=["fake"]
try:l.append_event(x);raise AssertionError
except ValueError as e:assert str(e)=="successful_outcome_cannot_have_failed_checks"
x=dict(a); x["advisory_only"]=False
try:l.append_event(x);raise AssertionError
except ValueError as e:assert str(e)=="advisory_only_required"
x=dict(a); x["event_type"]="shell_command_result"
try:l.append_event(x);raise AssertionError
except ValueError as e:assert str(e)=="unsupported_event_type"
lines=p.read_text().splitlines(); first=json.loads(lines[0]); first["outcome"]="failed"; lines[0]=json.dumps(first,sort_keys=True); p.write_text("\n".join(lines)+"\n")
bad=PromotionOutcomeLearningLedger(p); v=bad.verify_integrity(); assert not v.ok and v.bad_line==1 and v.reason=="record_hash_mismatch"
for fn in (bad.summarize, lambda:bad.append_event(a)):
    try:fn();raise AssertionError
    except PromotionLearningIntegrityError:pass
print(json.dumps({"hash_chained_promotion_learning":"pass","success_and_failure_summary":"pass","recurring_blocker_signal":"pass","privacy_minimised_storage":"pass","successful_outcome_cannot_smuggle_failure":"pass","advisory_only_enforced":"pass","unsupported_event_rejected":"pass","tamper_detection":"pass","corrupt_summary_fails_closed":"pass","corrupt_append_fails_closed":"pass"},indent=2))
