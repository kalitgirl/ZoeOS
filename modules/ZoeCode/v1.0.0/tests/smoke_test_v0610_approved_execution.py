import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from zoeos_integration.coding import ApprovedCodingExecutor, CodingPreviewError


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = json.loads((ROOT / "TRUSTED_EXECUTION_TEST_REGISTRY.json").read_text(encoding="utf-8"))
KEY = b"z" * 32


def preview_for(path: Path, content: str, *, proposed: str, test_id: str = "python_compile"):
    import hashlib
    old = path.read_bytes() if path.exists() else None
    operation = "update" if old is not None else "create"
    return {
        "mode": "preview_only",
        "proposal_only": True,
        "request_id": "zoecode_test_request_001",
        "context_manifest": {"fingerprint": "a" * 64},
        "proposed_edits": [{
            "path": path.name,
            "operation": operation,
            "base_sha256": hashlib.sha256(old).hexdigest() if old is not None else None,
            "proposed_sha256": hashlib.sha256(proposed.encode()).hexdigest(),
            "size_bytes": len(proposed.encode()),
            "content": proposed,
        }],
        "test_preview": [{"test_id": test_id, "execution_performed": False}],
    }


repo = Path(tempfile.mkdtemp(prefix="zoecode-approved-"))
app = repo / "app.py"
app.write_text('def greet():\n    return "old"\n', encoding="utf-8")
executor = ApprovedCodingExecutor(repo, KEY, REGISTRY)
assert executor.health()["model_write_authority"] is False

preview = preview_for(app, app.read_text(), proposed='def greet():\n    return "hello"\n')
approval = executor.issue_approval(preview, now=100)
result = executor.apply(preview, approval, now=101)
assert result["ok"] and result["applied"]
assert app.read_text(encoding="utf-8") == 'def greet():\n    return "hello"\n'
assert result["tests"][0]["passed"]

try:
    executor.apply(preview, approval, now=102)
    raise AssertionError("single-use approval accepted twice")
except CodingPreviewError as exc:
    assert "approval_already_consumed" in str(exc)

tamper = preview_for(app, app.read_text(), proposed='def greet():\n    return "tampered"\n')
tamper_approval = executor.issue_approval(tamper, now=200)
tamper["proposed_edits"][0]["content"] = 'def greet():\n    return "different"\n'
try:
    executor.apply(tamper, tamper_approval, now=201)
    raise AssertionError("tampered preview accepted")
except CodingPreviewError as exc:
    assert "approved_edit_hash_mismatch" in str(exc)

expired = preview_for(app, app.read_text(), proposed='def greet():\n    return "later"\n')
expired_approval = executor.issue_approval(expired, now=300)
try:
    executor.apply(expired, expired_approval, now=901)
    raise AssertionError("expired approval accepted")
except CodingPreviewError as exc:
    assert "approval_expired" in str(exc)

drift = preview_for(app, app.read_text(), proposed='def greet():\n    return "approved"\n')
drift_approval = executor.issue_approval(drift, now=1000)
app.write_text('def greet():\n    return "someone else changed this"\n', encoding="utf-8")
try:
    executor.apply(drift, drift_approval, now=1001)
    raise AssertionError("repository drift accepted")
except CodingPreviewError as exc:
    assert "repository_changed_since_preview" in str(exc) or "create_target_already_exists" in str(exc)

failure_repo = Path(tempfile.mkdtemp(prefix="zoecode-failure-"))
failure_app = failure_repo / "broken.py"
failure_app.write_text("value = 1\n", encoding="utf-8")
failure_executor = ApprovedCodingExecutor(failure_repo, KEY, REGISTRY)
failure_preview = preview_for(failure_app, failure_app.read_text(), proposed="def broken(:\n")
failure_approval = failure_executor.issue_approval(failure_preview, now=2000)
failure_result = failure_executor.apply(failure_preview, failure_approval, now=2001)
assert not failure_result["ok"] and not failure_result["workspace_mutated"]
assert failure_app.read_text(encoding="utf-8") == "value = 1\n"

print("ZoeCode v1.0 approved execution smoke test passed")
