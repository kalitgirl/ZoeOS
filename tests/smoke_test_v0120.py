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
    "inspect_before_change": ["CONTROL_A.json"],
    "required_validation": ["smoke"]
}))
(project / "CONTROL_A.json").write_text("{}")

ledger_path = project / "EXECUTION_LEARNING.jsonl"
ledger = ExecutionLearningLedger(ledger_path)

def receipt(i, status, blockers=(), error=None, started=False, succeeded=False):
    return {
        "execution_id": f"exec_{i}",
        "skill_id": "web_research" if blockers else "local_tool",
        "status": status,
        "preflight_ready": status != "blocked",
        "blockers": list(blockers),
        "warnings": [],
        "started": started,
        "succeeded": succeeded,
        "error": error,
        "result_summary": {"must_not_be_used":"secret"},
        "created_at": "2026-08-09T00:00:00+00:00",
        "completed_at": "2026-08-09T00:00:01+00:00",
    }

ledger.append_receipt(receipt(1, "blocked", ["permission_missing:network.read"]))
ledger.append_receipt(receipt(2, "blocked", ["permission_missing:network.read"]))

plan = NextStepPlanner(project).propose()
assert plan["state"]["execution_learning_status"] == "verified"
assert plan["recommended"]["proposal_id"] == "investigate_execution_blocker_permission_missing_network_read"
assert plan["recommended"]["source"] == "verified_execution_learning"
assert plan["recommended"]["executable"] is False

(project / "DEVELOPMENT_LEDGER.jsonl").write_text(json.dumps({
    "metadata":{"failed_checks":["external_sha256"]}
}) + "\n")
release_first = NextStepPlanner(project).propose()
assert release_first["recommended"]["proposal_id"] == "harden_external_sha256"
assert release_first["recommended"]["source"] == "release_validation_history"

(project / "CONTROL_A.json").unlink()
repair = NextStepPlanner(project).propose()
assert repair["recommended"]["proposal_id"] == "repair_control_files"
assert repair["recommended"]["source"] == "control_plane"

(project / "CONTROL_A.json").write_text("{}")
(project / "DEVELOPMENT_LEDGER.jsonl").unlink()
ledger.append_receipt(receipt(3, "failed", error="RuntimeError: provider A", started=True))
ledger.append_receipt(receipt(4, "failed", error="RuntimeError: provider B", started=True))
runtime_plan = NextStepPlanner(project).propose()
ids = [runtime_plan["recommended"]["proposal_id"]] + [x["proposal_id"] for x in runtime_plan["alternatives"]]
assert "harden_runtime_failure_runtimeerror" in ids

lines = ledger_path.read_text().splitlines()
first = json.loads(lines[0])
first["status"] = "succeeded"
lines[0] = json.dumps(first, sort_keys=True)
ledger_path.write_text("\n".join(lines) + "\n")

corrupt = NextStepPlanner(project).propose()
assert corrupt["state"]["execution_learning_status"] == "corrupt"
assert corrupt["state"]["execution_learning_signals"] == []
assert corrupt["recommended"]["source"] == "static"
assert corrupt["recommended"]["proposal_id"] == "add_project_state_snapshot"

no_ledger = tmp / "no_ledger"
no_ledger.mkdir()
(no_ledger / "SELF_INSPECTION_MANIFEST.json").write_text(json.dumps({
    "inspect_before_change": [],
    "required_validation": []
}))
absent = NextStepPlanner(no_ledger).propose()
assert absent["state"]["execution_learning_status"] == "absent"
assert absent["recommended"]["source"] == "static"

live = json.loads((root / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
assert live["version"] == "0.12.0"
assert live["zoeforge"]["engine"] == "ZoeForge v1.1 / Hunyuan3D-2mv"
assert live["visual_runtime"]["renderer"] == "webgl_mesh_deformation"
assert live["cognitive_core"]["learning_planner_mode"] == "advisory_ranking_only"

print(json.dumps({
    "verified_execution_learning_influences_ranking":"pass",
    "learned_proposal_non_executable":"pass",
    "release_failure_outranks_learning":"pass",
    "missing_control_file_outranks_learning":"pass",
    "runtime_failure_signal_available":"pass",
    "corrupt_ledger_ignored":"pass",
    "absent_ledger_falls_back_safely":"pass",
    "zoeforge_v11_preserved":"pass",
    "visual_runtime_preserved":"pass"
}, indent=2))
