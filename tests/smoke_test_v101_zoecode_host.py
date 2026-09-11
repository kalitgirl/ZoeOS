from __future__ import annotations

from email.message import Message
import json
from pathlib import Path
import shutil
import sys
import tempfile
from urllib import request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.zoecode_host import LocalStructuredModel, OwnerSessionGate, ZoeCodeHost, ZoeCodeHostError


for endpoint in (
    "https://127.0.0.1:8089/v1/chat/completions",
    "http://example.com:8089/v1/chat/completions",
    "http://user:pass@127.0.0.1:8089/v1/chat/completions",
):
    try:
        LocalStructuredModel(endpoint)
        raise AssertionError("unsafe model endpoint accepted")
    except ZoeCodeHostError:
        pass

model = LocalStructuredModel("http://127.0.0.1:8089/v1/chat/completions")
captured = {}


def fake_open(req: request.Request):
    captured["headers"] = dict(req.header_items())
    captured["body"] = json.loads(req.data)
    return {"choices": [{"message": {"content": '{"ok": true}'}}]}


model._open_json = fake_open
assert model.generate("unit", {"x": 1}, {"type": "object"}) == {"ok": True}
assert not any(key.lower() == "authorization" for key in captured["headers"])
assert captured["body"]["response_format"]["type"] == "json_schema"

gate = OwnerSessionGate("owner-secret")
headers = Message()
headers["Cookie"] = "zoeos_owner=owner-secret"
assert gate.token_from_headers(headers) == "owner-secret"
allowed = dict(
    client_host="127.0.0.1",
    host_header="127.0.0.1:8765",
    server_port=8765,
    token="owner-secret",
    origin="http://127.0.0.1:8765",
)
assert gate.authorize(**allowed)
for changed in (
    {"client_host": "192.168.1.2"},
    {"host_header": "evil.example:8765"},
    {"token": "wrong"},
    {"origin": "http://evil.example:8765"},
):
    attempt = dict(allowed)
    attempt.update(changed)
    assert not gate.authorize(**attempt)


class FakeStructuredModel:
    endpoint = "http://127.0.0.1:8089/v1/chat/completions"

    def health(self):
        return {"ok": True, "api_keys_required": False}

    def generate(self, stage, payload, _schema):
        if stage == "prompt_to_spec":
            return {
                "title": "Improve greeting",
                "goal": "Change the greeting safely.",
                "acceptance_criteria": ["The new greeting compiles."],
                "constraints": ["Use one file."],
                "out_of_scope": ["Dependencies."],
            }
        if stage == "change_plan":
            return {
                "summary": "Update the sample.",
                "files": [{"path": "app.py", "operation": "update", "reason": "Requested change."}],
                "test_ids": ["python_compile"],
            }
        current = payload["files"][0]
        return {
            "summary": "Updated greeting.",
            "edits": [{
                "path": "app.py",
                "operation": "update",
                "base_sha256": current["sha256"],
                "content": 'def greet():\n    return "hello from ZoeCode"\n',
            }],
        }


root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="zoecode-host-smoke-") as temporary:
    project = Path(temporary)
    shutil.copytree(root / "modules" / "ZoeCode", project / "modules" / "ZoeCode")
    app = project / "app.py"
    app.write_text('def greet():\n    return "old"\n', encoding="utf-8")
    host = ZoeCodeHost(project, model=FakeStructuredModel())
    preview = host.preview("Improve the greeting", declared_paths=["app.py"])
    assert preview["apply_supported"] is True
    assert app.read_text(encoding="utf-8").endswith('"old"\n')
    result = host.apply(preview["request_id"], confirmed=True)
    assert result["ok"] and result["applied"]
    assert "hello from ZoeCode" in app.read_text(encoding="utf-8")
    assert host.ledger.verify() == {"ok": True, "record_count": 1}
    receipt_text = host.ledger.path.read_text(encoding="utf-8")
    assert "Improve the greeting" not in receipt_text
    assert "app.py" not in receipt_text

print("v1.0.1 ZoeCode host smoke test passed")

