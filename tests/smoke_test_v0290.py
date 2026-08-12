import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from zoeos_integration.self_change_preflight import SelfChangePreflight
from zoeos_integration.preflight_learning import PreflightLearningLedger,PreflightLedgerIntegrityError
from zoeos_integration.next_step_planner import NextStepPlanner

tmp=Path(tempfile.mkdtemp())
(tmp/"zoeos_integration").mkdir()
(tmp/"README.md").write_text("r")
(tmp/"CONTROL.json").write_text("{}")
(tmp/"zoeos_integration"/"target.py").write_text("x=1")
(tmp/"SELF_INSPECTION_MANIFEST.json").write_text(json.dumps({
    "inspect_before_change":["README.md","CONTROL.json"],
    "required_validation":["smoke","compile"]
}))

ledger_path=tmp/"PREFLIGHT_LEARNING.jsonl"
ledger=PreflightLearningLedger(ledger_path)
preflight=SelfChangePreflight(
    tmp,
    {"inspect_before_change":["README.md","CONTROL.json"]},
    {"allowed_prefixes":["zoeos_integration/"],"required_tests":["smoke","compile"],"max_files":4},
    learning_hook=ledger,
)
proposal={"proposal_id":"p1","title":"Safe change","success_condition":"tests pass","executable":False}

bundle=preflight.prepare(proposal,touched_files=["zoeos_integration/target.py"],system_version="0.29.0")
assert bundle["report"]["ready_to_stage"] is True
assert preflight.revalidate(bundle)["ready_to_stage"] is True

(tmp/"README.md").write_text("TOP_SECRET_CONTROL_CONTENT")
assert preflight.revalidate(bundle)["ready_to_stage"] is False
assert preflight.revalidate(bundle)["ready_to_stage"] is False

verify=ledger.verify_integrity()
assert verify.ok and verify.record_count==4
signals=ledger.learning_signals(min_count=2)
assert any(x["key"]=="project_state_drift" and x["count"]>=2 for x in signals)
assert all(x["advisory_only"] for x in signals)

raw=ledger_path.read_text()
assert "Safe change" not in raw
assert "TOP_SECRET_CONTROL_CONTENT" not in raw
assert "tests pass" not in raw

plan=NextStepPlanner(tmp,preflight_ledger_path=ledger_path).propose()
assert plan["state"]["preflight_learning_status"]=="verified"
ids=[plan["recommended"]["proposal_id"]]+[x["proposal_id"] for x in plan["alternatives"]]
assert "harden_preflight_project_state_drift" in ids
learned=next(x for x in [plan["recommended"],*plan["alternatives"]] if x["proposal_id"]=="harden_preflight_project_state_drift")
assert learned["source"]=="verified_preflight_learning"
assert learned["executable"] is False

lines=ledger_path.read_text().splitlines()
first=json.loads(lines[0]); first["ready_to_stage"]=False
lines[0]=json.dumps(first,sort_keys=True)
ledger_path.write_text("\n".join(lines)+"\n")
bad=PreflightLearningLedger(ledger_path)
assert not bad.verify_integrity().ok
try:
    bad.learning_signals()
    raise AssertionError("tampered ledger was learned from")
except PreflightLedgerIntegrityError:
    pass

ignored=NextStepPlanner(tmp,preflight_ledger_path=ledger_path).propose()
assert ignored["state"]["preflight_learning_status"]=="corrupt"
assert ignored["state"]["preflight_learning_signals"]==[]
assert ignored["recommended"]["source"]=="static"

class Broken:
    def __call__(self,event): raise RuntimeError("ledger unavailable")
(tmp/"README.md").write_text("r")
safe=SelfChangePreflight(
    tmp,{"inspect_before_change":["README.md","CONTROL.json"]},
    {"allowed_prefixes":["zoeos_integration/"],"required_tests":["smoke","compile"],"max_files":4},
    learning_hook=Broken(),
)
assert safe.prepare(proposal,touched_files=["zoeos_integration/target.py"])["report"]["ready_to_stage"] is True

print(json.dumps({
 "preflight_outcomes_hash_chained":"pass",
 "successful_preflights_not_failure_signals":"pass",
 "recurring_preflight_failure_signal":"pass",
 "privacy_minimised_preflight_learning":"pass",
 "planner_consumes_verified_preflight_learning":"pass",
 "learned_proposal_non_executable":"pass",
 "tamper_detection":"pass",
 "tampered_learning_ignored":"pass",
 "learning_hook_failure_isolated":"pass"
},indent=2))
