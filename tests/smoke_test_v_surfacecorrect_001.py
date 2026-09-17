"""Dependency-free registration and real host receipt contract."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from skills.surfacecorrect.service import PERMISSIONS, SurfaceCorrectRunner, chat_payload
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry

registry, ids = SkillRegistry.discover(ROOT / "skills")
assert "surfacecorrect" in ids
assert registry.get("surfacecorrect").name == "ZoeSurfaceCorrect"
runner = SurfaceCorrectRunner()
session = ZoeCognitiveSession(registry, ZoeOrchestrator(registry, ConnectivityState(False)), bindings={
    "surfacecorrect": SkillBinding(runner.execute, PERMISSIONS, payload_builder=chat_payload),
})
help_turn = session.respond("ZoeSurfaceCorrect help")
assert help_turn.ok and help_turn.execution_receipt["status"] == "succeeded"
assert help_turn.execution_receipt["result_summary"]["action"] == "help"
bad_turn = session.respond('/skill surfacecorrect {"action": broken}')
assert not bad_turn.ok and bad_turn.execution_receipt["status"] == "failed"
assert "valid JSON" in bad_turn.message
session.bind("surfacecorrect", SkillBinding(runner.execute, payload_builder=chat_payload))
blocked = session.respond("/skill surfacecorrect help")
assert not blocked.ok and blocked.execution_receipt["status"] == "blocked"
print(json.dumps({"surfacecorrect_registration": "pass", "help_receipt": "pass",
                  "invalid_request_failure_receipt": "pass", "permission_gate": "pass"}))
