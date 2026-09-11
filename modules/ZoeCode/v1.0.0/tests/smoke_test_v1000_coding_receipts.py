import json
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.coding import CodingPreviewError, CodingProposalStore, CodingReceiptLedger  # noqa: E402


clock = [100]
store = CodingProposalStore(ttl_seconds=30, max_pending=1, clock=lambda: clock[0])
preview = {"request_id": "zoecode_v1_test", "content": "private source"}
metadata = store.put(preview)
assert metadata["confirmation_required"] is True and store.count() == 1
preview["content"] = "mutated caller value"
assert store.claim("zoecode_v1_test")["content"] == "private source"
try:
    store.claim("zoecode_v1_test")
    raise AssertionError("proposal replay accepted")
except CodingPreviewError as exc:
    assert str(exc) == "proposal_not_found_or_expired"

store.put({"request_id": "zoecode_expiring", "content": "secret"})
clock[0] = 131
assert store.count() == 0

with tempfile.TemporaryDirectory() as temporary:
    path = Path(temporary) / "coding.jsonl"
    ledger = CodingReceiptLedger(path)
    ledger.append({
        "ok": True,
        "request_id": "zoecode_private_id",
        "applied": True,
        "workspace_mutated": True,
        "committed_paths": ["private/project.py"],
        "tests": [{
            "test_id": "python_smoke",
            "passed": True,
            "timed_out": False,
            "exit_code": 0,
            "duration_ms": 4,
            "output": "private output",
        }],
        "prompt": "private prompt",
        "source": "private source",
    })
    assert ledger.verify() == {"ok": True, "record_count": 1}
    serialized = path.read_text()
    for forbidden in ("private prompt", "private source", "private output", "private/project.py", "zoecode_private_id"):
        assert forbidden not in serialized
    record = json.loads(serialized)
    record["applied"] = False
    path.write_text(json.dumps(record) + "\n")
    assert ledger.verify()["reason"] == "record_hash_mismatch"

print("v1.0.0 proposal and privacy receipt smoke test passed")
