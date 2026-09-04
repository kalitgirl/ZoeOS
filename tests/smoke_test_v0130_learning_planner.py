import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_integration.next_step_planner import NextStepPlanner

root = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp())
project = tmp / "project"
project.mkdir()

(project / "SELF_INSPECTION_MANIFEST.json").write_text(json.dumps({
    "inspect_before_change":["CONTROL.json"],
    "required_validation":["smoke"]
}))
(project / "CONTROL.json").write_text("{}")

ledger = ExecutionLearningLedger(project / "EXECUTION_LEARNING.jsonl")

def receipt(i,status,blockers=(),error=None,started=False):
    return {
        "execution_id":f"exec_{i}",
        "skill_id":"web_research" if blockers else "local_tool",
        "status":status,
        "preflight_ready":status!="blocked",
        "blockers":list(blockers),
        "warnings":[],
        "started":started,
        "succeeded":status=="succeeded",
        "error":error,
        "result_summary":{"private":"not persisted"},
        "created_at":"2026-08-09T00:00:00+00:00",
        "completed_at":"2026-08-09T00:00:01+00:00"
    }

ledger.append_receipt(receipt(1,"blocked",["permission_missing:network.read"]))
ledger.append_receipt(receipt(2,"blocked",["permission_missing:network.read"]))
learned = NextStepPlanner(project).propose()
assert learned["recommended"]["proposal_id"] == "investigate_execution_blocker_permission_missing_network_read"
assert learned["recommended"]["source"] == "verified_execution_learning"
assert learned["recommended"]["executable"] is False

(project / "DEVELOPMENT_LEDGER.jsonl").write_text(
    json.dumps({"metadata":{"failed_checks":["external_sha256"]}})+"\n"
)
release_first = NextStepPlanner(project).propose()
assert release_first["recommended"]["proposal_id"] == "harden_external_sha256"
assert release_first["recommended"]["source"] == "release_validation_history"

(project / "CONTROL.json").unlink()
control_first = NextStepPlanner(project).propose()
assert control_first["recommended"]["proposal_id"] == "repair_control_files"
assert control_first["recommended"]["source"] == "control_plane"

(project / "CONTROL.json").write_text("{}")
(project / "DEVELOPMENT_LEDGER.jsonl").unlink()
ledger.append_receipt(receipt(3,"failed",error="RuntimeError: A",started=True))
ledger.append_receipt(receipt(4,"failed",error="RuntimeError: B",started=True))
runtime = NextStepPlanner(project).propose()
all_ids = [runtime["recommended"]["proposal_id"]] + [x["proposal_id"] for x in runtime["alternatives"]]
assert "harden_runtime_failure_runtimeerror" in all_ids

path = project / "EXECUTION_LEARNING.jsonl"
lines = path.read_text().splitlines()
first = json.loads(lines[0])
first["status"] = "succeeded"
lines[0] = json.dumps(first, sort_keys=True)
path.write_text("\n".join(lines)+"\n")

corrupt = NextStepPlanner(project).propose()
assert corrupt["state"]["execution_learning_status"] == "corrupt"
assert corrupt["state"]["execution_learning_signals"] == []
assert corrupt["recommended"]["source"] == "static"

manifest = json.loads((root / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
version = tuple(int(part) for part in manifest["version"].split(".")[:3])
planner_version = tuple(int(part) for part in manifest["cognitive_core"]["next_step_planner_component_version"].split(".")[:3])
assert version >= (0, 12, 0)
assert manifest["cognitive_core"]["model_backed_chat_transport"] is True
assert manifest["cognitive_core"]["fake_skill_success_forbidden"] is True
assert planner_version >= (0, 13, 0)
assert manifest["cognitive_core"]["learning_planner_mode"] == "advisory_ranking_only"
assert manifest["cognitive_core"]["corrupt_learning_data_can_influence_planning"] is False
assert manifest["zoeforge"]["chat_execution_connected"] is True
assert manifest["visual_runtime"]["renderer"] == "webgl_mesh_deformation"

print(json.dumps({
    "verified_learning_influences_planner":"pass",
    "learned_proposals_non_executable":"pass",
    "release_failures_outrank_learning":"pass",
    "control_plane_outranks_learning":"pass",
    "runtime_failure_signal":"pass",
    "corrupt_learning_ignored":"pass",
    "v012_or_later_model_backed_contract_preserved":"pass",
    "planner_component_v013_or_later_preserved":"pass",
    "zoeforge_chat_binding_preserved":"pass",
    "webgl_avatar_contract_preserved":"pass"
}, indent=2))
