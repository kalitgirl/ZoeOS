import json
import sys
import tempfile
from pathlib import Path
from threading import Thread
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.cognitive_session import SkillBinding, ZoeCognitiveSession
from zoeos_integration.cognitive_transport import (
    CognitiveReply,
    CognitiveTransport,
    LocalFallbackTransport,
    OpenAIResponsesTransport,
    default_transport,
)
from zoeos_integration.connectivity import ConnectivityState
from zoeos_integration.execution_learning import ExecutionLearningLedger
from zoeos_integration.orchestrator import ZoeOrchestrator
from zoeos_integration.skill_registry import SkillRegistry, SkillSpec
from zoeos_ui.runtime import ZoeVisualRuntime


class FakeTransport(CognitiveTransport):
    name = "fake_model"

    def __init__(self, *, fail=False):
        self.calls = []
        self.fail = fail

    @property
    def configured(self):
        return True

    def health(self):
        return {"ok": True, "provider": self.name, "configured": True}

    def generate(self, messages, *, instructions):
        self.calls.append({"messages": list(messages), "instructions": instructions})
        if self.fail:
            return CognitiveReply(
                False,
                provider=self.name,
                model="fake",
                response_id="resp_failed",
                usage={"input_tokens": 4, "total_tokens": 4},
                error="simulated_down",
                metrics={"latency_ms": 2.5, "input_tokens": 4, "total_tokens": 4},
            )
        return CognitiveReply(
            True,
            "I’m connected through the Cognitive Core.",
            self.name,
            "fake-model",
            "resp_test",
            {"total_tokens": 12},
            metrics={"latency_ms": 1.25, "total_tokens": 12},
        )


class FakeHTTPResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


transport = OpenAIResponsesTransport(
    api_key="test-secret-key",
    model="gpt-6-luna",
    base_url="https://example.invalid/v1",
)
with patch("zoeos_integration.cognitive_transport.request.urlopen") as urlopen:
    urlopen.return_value = FakeHTTPResponse({
        "id": "resp_123",
        "model": "gpt-6-luna",
        "output": [{"content": [{"type": "output_text", "text": "Hello from Zoe."}]}],
        "usage": {
            "input_tokens": 1200,
            "input_tokens_details": {"cached_tokens": 700, "cache_write_tokens": 300},
            "output_tokens": 80,
            "output_tokens_details": {"reasoning_tokens": 20},
            "total_tokens": 1280,
        },
    })
    reply = transport.generate([{"role": "user", "content": "hello"}], instructions="You are Zoe")
    assert reply.ok
    assert reply.text == "Hello from Zoe."
    assert reply.response_id == "resp_123"
    request_obj = urlopen.call_args.args[0]
    request_body = json.loads(request_obj.data.decode("utf-8"))
    assert request_body["model"] == "gpt-6-luna"
    assert request_body["reasoning"] == {"effort": "low"}
    assert request_body["text"] == {"verbosity": "low"}
    assert request_body["max_output_tokens"] == 1200
    assert request_body["prompt_cache_options"] == {"mode": "implicit", "ttl": "30m"}
    assert request_body["input"][-1] == {"role": "user", "content": "hello"}
    assert request_body["instructions"] == "You are Zoe"
    assert reply.metrics["input_tokens"] == 1200
    assert reply.metrics["cached_input_tokens"] == 700
    assert reply.metrics["cache_write_tokens"] == 300
    assert reply.metrics["output_tokens"] == 80
    assert reply.metrics["reasoning_tokens"] == 20
    assert reply.metrics["total_tokens"] == 1280
    assert reply.metrics["latency_ms"] >= 0
health = transport.health()
assert health["configured"] is True
assert health["reasoning_effort"] == "low"
assert health["verbosity"] == "low"
assert health["max_output_tokens"] == 1200
assert health["prompt_cache_mode"] == "implicit"
assert health["prompt_cache_ttl"] == "30m"
assert "api_key" not in health
assert "test-secret-key" not in json.dumps(health)

with patch("zoeos_integration.cognitive_transport.request.urlopen") as urlopen:
    urlopen.return_value = FakeHTTPResponse({
        "id": "resp_cache",
        "model": "gpt-6-luna",
        "output": [{"content": [{"type": "output_text", "text": "Cached structure."}]}],
        "usage": {"input_tokens": 10, "output_tokens": 2, "total_tokens": 12},
    })
    cache_instructions = (
        "# Identity\nStable Zoe instructions.\n"
        "# Execution truthfulness\nStable execution rules.\n"
        "# Runtime context\n"
        "<capabilities>dynamic state</capabilities>"
    )
    cached_reply = transport.generate(
        [{"role": "user", "content": "hello again"}],
        instructions=cache_instructions,
    )
    assert cached_reply.ok
    cache_body = json.loads(urlopen.call_args.args[0].data.decode("utf-8"))
    assert cache_body["prompt_cache_options"] == {"mode": "implicit", "ttl": "30m"}
    assert cache_body["instructions"] == cache_instructions
    assert cache_body["instructions"].index("# Identity") < cache_body["instructions"].index("# Runtime context")
    assert cache_body["input"] == [{"role": "user", "content": "hello again"}]

with patch.dict(
    "zoeos_integration.cognitive_transport.os.environ",
    {
        "OPENAI_API_KEY": "",
        "ZOEOS_OPENAI_REASONING_EFFORT": "invalid-effort",
        "ZOEOS_OPENAI_VERBOSITY": "invalid-verbosity",
        "ZOEOS_OPENAI_MAX_OUTPUT_TOKENS": "not-an-integer",
    },
    clear=False,
):
    fallback_from_invalid_provider_env = default_transport()
assert isinstance(fallback_from_invalid_provider_env, LocalFallbackTransport)

with patch.dict(
    "zoeos_integration.cognitive_transport.os.environ",
    {
        "ZOEOS_OPENAI_REASONING_EFFORT": "",
        "ZOEOS_OPENAI_VERBOSITY": "",
    },
    clear=False,
):
    compatibility_transport = OpenAIResponsesTransport(
        api_key="test-secret-key",
        model="gpt-4.1",
        base_url="https://example.invalid/v1",
    )
with patch("zoeos_integration.cognitive_transport.request.urlopen") as urlopen:
    urlopen.return_value = FakeHTTPResponse({
        "id": "resp_compat",
        "model": "gpt-4.1",
        "output": [{"content": [{"type": "output_text", "text": "Compatibility reply."}]}],
        "usage": {"total_tokens": 7},
    })
    compatibility_reply = compatibility_transport.generate(
        [{"role": "user", "content": "hello"}],
        instructions="compatibility",
    )
    assert compatibility_reply.ok
    compatibility_body = json.loads(urlopen.call_args.args[0].data.decode("utf-8"))
    assert "reasoning" not in compatibility_body
    assert "text" not in compatibility_body
    assert "prompt_cache_options" not in compatibility_body
    assert compatibility_body["max_output_tokens"] == 1200

fallback = LocalFallbackTransport()
fallback_reply = fallback.generate([{"role": "user", "content": "hello"}], instructions="x")
assert fallback_reply.ok and "OPENAI_API_KEY" in fallback_reply.text

forge = SkillSpec(
    "forge", "ZoeForge", "ZoeForge", "3D generation",
    metadata={"permissions": ["files.read", "workspace.write", "process.execute"], "status": "registered"},
)
animation = SkillSpec(
    "animation", "Zoe Animation", "Animation", "Animation orchestration",
    metadata={"permissions": ["models.use"], "status": "registered"},
)
registry = SkillRegistry([forge, animation])
avatar = AvatarActivityController()
orchestrator = ZoeOrchestrator(registry, ConnectivityState(False), avatar)
tmp = Path(tempfile.mkdtemp())
ledger = ExecutionLearningLedger(tmp / "executions.jsonl")
model = FakeTransport()
executed = []


def forge_executor(payload):
    executed.append(dict(payload))
    return {"ok": True, "job_id": "test-job", "status": "queued"}


session = ZoeCognitiveSession(
    registry,
    orchestrator,
    transport=model,
    bindings={
        "forge": SkillBinding(
            forge_executor,
            frozenset({"files.read", "workspace.write", "process.execute"}),
            health=lambda: True,
            payload_builder=lambda text: {"job_id": "test-job", "source": "chat"},
        )
    },
    execution_event_hook=ledger,
    learning_signals_provider=ledger.learning_signals,
)

forge_turn = session.respond("generate a 3d model of Zoe")
assert forge_turn.ok
assert forge_turn.skill_id == "forge"
assert forge_turn.execution_receipt["status"] == "succeeded"
assert executed == [{"job_id": "test-job", "source": "chat"}]
assert model.calls == []
assert ledger.verify_integrity().ok and ledger.verify_integrity().record_count == 1

missing_turn = session.respond("animate this character")
assert not missing_turn.ok
assert missing_turn.skill_id == "animation"
assert "not connected" in missing_turn.message.lower()
assert model.calls == []

avatar_turn = session.respond("wave")
assert avatar_turn.ok and avatar_turn.event == "wave"
assert avatar_turn.provider == "local_avatar_command"
assert model.calls == []

chat_turn = session.respond("hello Zoe", history=[{"role": "user", "content": "hello Zoe"}])
assert chat_turn.ok
assert chat_turn.provider == "fake_model"
assert chat_turn.model == "fake-model"
assert chat_turn.metadata["metrics"]["latency_ms"] == 1.25
assert chat_turn.metadata["metrics"]["total_tokens"] == 12
assert "Cognitive Core" in chat_turn.message
assert len(model.calls) == 1
instructions = model.calls[0]["instructions"]
assert "# Execution truthfulness" in instructions
assert "Never claim you searched, generated" in instructions
assert "# Runtime context" in instructions
assert "<capabilities>" in instructions
assert "unless the host has supplied a successful execution result" in instructions
assert "inventing success" in instructions
assert "advisory" in instructions.lower()

failed_model = FakeTransport(fail=True)
failed_session = ZoeCognitiveSession(registry, orchestrator, transport=failed_model)
failed_turn = failed_session.respond("hello")
assert not failed_turn.ok
assert failed_turn.provider_error == "simulated_down"
assert failed_turn.metadata["response_id"] == "resp_failed"
assert failed_turn.metadata["usage"]["input_tokens"] == 4
assert failed_turn.metadata["metrics"]["latency_ms"] == 2.5
assert failed_turn.metadata["metrics"]["total_tokens"] == 4
assert "not going to invent" in failed_turn.message

threaded_ledger = ExecutionLearningLedger(tmp / "threaded.jsonl")


def append_receipt(index):
    threaded_ledger.append_receipt({
        "execution_id": f"exec_{index}",
        "skill_id": "forge",
        "status": "succeeded",
        "preflight_ready": True,
        "blockers": [],
        "warnings": [],
        "started": True,
        "succeeded": True,
        "error": None,
        "created_at": "2026-08-09T00:00:00+00:00",
        "completed_at": "2026-08-09T00:00:01+00:00",
    })


threads = [Thread(target=append_receipt, args=(index,)) for index in range(12)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
threaded_check = threaded_ledger.verify_integrity()
assert threaded_check.ok and threaded_check.record_count == 12

runtime = ZoeVisualRuntime(avatar, session)
runtime_reply = runtime.chat("hello Zoe")
assert runtime_reply["development_adapter"] is False
assert runtime_reply["cognitive_provider"] == "fake_model"
assert runtime_reply["message"] == "I’m connected through the Cognitive Core."

manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
version = tuple(int(part) for part in manifest["version"].split(".")[:3])
assert version >= (0, 12, 0)
assert manifest["cognitive_core"]["model_backed_chat_transport"] is True
assert manifest["cognitive_core"]["fake_skill_success_forbidden"] is True
assert manifest["cognitive_core"]["execution_learning_thread_safe"] is True
assert manifest["cognitive_transport"]["primary_protocol"] == "openai_responses"
assert manifest["cognitive_transport"]["sdk_dependency_required"] is False
assert manifest["cognitive_transport"]["prompt_cache_mode"] == "implicit"
assert manifest["cognitive_transport"]["prompt_cache_ttl"] == "30m"
assert manifest["cognitive_transport"]["response_metrics_include_cached_tokens"] is True
assert manifest["zoeforge"]["chat_execution_connected"] is True
assert manifest["internet"]["fake_search_animation_forbidden"] is True

print(json.dumps({
    "v012_openai_responses_transport": "pass",
    "v012_provider_secret_not_exposed": "pass",
    "v012_truthful_local_fallback": "pass",
    "v012_skill_before_model_routing": "pass",
    "v012_unconnected_skill_no_fake_success": "pass",
    "v012_avatar_command_local": "pass",
    "v012_model_conversation": "pass",
    "v012_provider_failure_truthful": "pass",
    "v012_execution_learning_hook": "pass",
    "v012_thread_safe_hash_ledger": "pass",
    "v012_visual_runtime_cognitive_session": "pass",
    "v012_or_later_manifest_compatibility": "pass",
    "v011_execution_learning_preserved": "pass",
    "v010_execution_receipts_preserved": "pass",
    "v082_avatar_runtime_preserved": "pass"
}, indent=2))
