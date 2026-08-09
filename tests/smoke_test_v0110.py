import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.skill_registry import SkillRegistry, SkillSpec
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.execution_learning import (
    ExecutionLearningLedger,
    ExecutionLedgerIntegrityError,
)

tmp = Path(tempfile.mkdtemp())
ledger_path = tmp / "executions.jsonl"
ledger = ExecutionLearningLedger(ledger_path)

web = SkillSpec(
    "web_research", "Web", "Research", "Fresh research",
    requires_internet=True,
    metadata={"permissions":["network.read"], "status":"registered"}
)
local = SkillSpec(
    "local_tool", "Local", "Utility", "Local utility",
    metadata={"permissions":[], "status":"registered"}
)
registry = SkillRegistry([web, local])

for _ in range(2):
    r = ZoeOrchestrator(registry, ConnectivityState(True)).execute_skill(
        "web_research",
        lambda p: {"must_not_run": True},
        granted_permissions=set(),
        healthy_skills={"web_research","local_tool"},
        event_hook=ledger,
    )
    assert r["status"] == "blocked"

success = ZoeOrchestrator(registry, ConnectivityState(True)).execute_skill(
    "local_tool",
    lambda p: {"private_result":"DO_NOT_PERSIST", "count":99},
    healthy_skills={"web_research","local_tool"},
    event_hook=ledger,
)
assert success["status"] == "succeeded"

for message in ("private endpoint A", "private endpoint B"):
    def fail(_, msg=message):
        raise RuntimeError(msg)
    failed = ZoeOrchestrator(registry, ConnectivityState(True)).execute_skill(
        "local_tool",
        fail,
        healthy_skills={"web_research","local_tool"},
        event_hook=ledger,
    )
    assert failed["status"] == "failed"

verification = ledger.verify_integrity()
assert verification.ok
assert verification.record_count == 5

raw = ledger_path.read_text(encoding="utf-8")
assert "DO_NOT_PERSIST" not in raw
assert "private_result" not in raw
assert "private endpoint A" not in raw
assert "private endpoint B" not in raw
assert '"error_class": "RuntimeError"' in raw

summary = ledger.summarize()
assert summary["record_count"] == 5
assert summary["by_status"] == {"blocked":2, "failed":2, "succeeded":1}
assert summary["blocker_counts"]["permission_missing:network.read"] == 2
assert summary["error_class_counts"]["RuntimeError"] == 2

signals = ledger.learning_signals(min_count=2)
assert {(x["kind"], x["key"], x["count"]) for x in signals} == {
    ("recurring_blocker", "permission_missing:network.read", 2),
    ("recurring_runtime_failure", "RuntimeError", 2),
}
assert all(x["advisory_only"] for x in signals)

tampered = tmp / "tampered.jsonl"
tampered.write_text(raw, encoding="utf-8")
lines = tampered.read_text(encoding="utf-8").splitlines()
first = json.loads(lines[0])
first["status"] = "succeeded"
lines[0] = json.dumps(first, sort_keys=True)
tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")

bad = ExecutionLearningLedger(tampered)
check = bad.verify_integrity()
assert not check.ok
assert check.bad_line == 1
assert check.reason == "record_hash_mismatch"

try:
    bad.summarize()
    raise AssertionError("tampered ledger was summarized")
except ExecutionLedgerIntegrityError:
    pass

try:
    bad.append_receipt(success)
    raise AssertionError("tampered ledger accepted append")
except ExecutionLedgerIntegrityError:
    pass

receipt = ZoeOrchestrator(registry, ConnectivityState(True)).execute_skill(
    "local_tool",
    lambda p: {"ok":True},
    healthy_skills={"web_research","local_tool"},
    event_hook=lambda event: (_ for _ in ()).throw(RuntimeError("ledger down")),
)
assert receipt["status"] == "succeeded"

system_manifest = json.loads(
    (Path(__file__).resolve().parents[1] / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8")
)
version = tuple(int(part) for part in system_manifest["version"].split(".")[:3])
assert version >= (0, 11, 0)
assert system_manifest["cognitive_core"]["execution_learning_ledger"] is True
assert system_manifest["cognitive_core"]["execution_learning_integrity"] == "sha256_hash_chain"
assert system_manifest["cognitive_core"]["execution_learning_privacy_minimized"] is True
assert system_manifest["zoeforge"]["engine"] == "ZoeForge v1.1 / Hunyuan3D-2mv"
assert system_manifest["zoeforge"]["fake_generation_forbidden"] is True

print(json.dumps({
    "v010_execution_hook_integration":"pass",
    "hash_chain_integrity":"pass",
    "privacy_minimized_storage":"pass",
    "status_summary":"pass",
    "recurring_blocker_learning_signal":"pass",
    "recurring_failure_learning_signal":"pass",
    "tamper_detection":"pass",
    "tampered_learning_fails_closed":"pass",
    "tampered_append_fails_closed":"pass",
    "ledger_hook_failure_does_not_rewrite_receipt":"pass",
    "v011_or_later_manifest_compatibility":"pass",
    "zoeforge_v11_manifest_preserved":"pass"
}, indent=2))
