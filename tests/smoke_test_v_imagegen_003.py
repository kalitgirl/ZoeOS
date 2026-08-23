import json
import tempfile
from pathlib import Path

from skills.imagegen.reference_lock import ReferenceLockError, build_reference_lock_plan
from skills.imagegen.runner import ImageRequest, ReferenceImage, plan_request
from skills.imagegen.local_backend import LocalBackendError, LocalModelConfig

root = Path(tempfile.mkdtemp())
ref_a = root / "a.png"
ref_b = root / "b.png"
ref_a.write_bytes(b"a")
ref_b.write_bytes(b"b")

plan = build_reference_lock_plan([
    {"source": str(ref_a), "role": "identity", "strength": 0.6},
    {"source": str(ref_b), "role": "identity", "strength": 0.9},
])
assert plan["identity"]["primary"]["source"] == str(ref_b.resolve())
assert plan["identity"]["primary"]["strength"] == 0.9
assert len(plan["identity"]["secondary"]) == 1
assert plan["identity"]["secondary"][0]["source"] == str(ref_a.resolve())
assert plan["identity"]["secondary_fusion"] == "planned_not_executed"
assert len(plan["fingerprint_sha256"]) == 64

same = build_reference_lock_plan([
    {"source": str(ref_a), "role": "identity", "strength": 0.6},
    {"source": str(ref_b), "role": "identity", "strength": 0.9},
])
assert same["fingerprint_sha256"] == plan["fingerprint_sha256"]

request = ImageRequest(
    prompt="portrait",
    references=(ReferenceImage(str(ref_b), "identity", 0.9),),
)
blocked = plan_request(request, providers=["local"], env={"ZOEIMAGEGEN_MODEL_PATH": str(root)})
assert blocked["ok"] is False
assert "identity_reference" in blocked["required_capabilities"]

ready = plan_request(
    request,
    providers=["local"],
    env={
        "ZOEIMAGEGEN_MODEL_PATH": str(root),
        "ZOEIMAGEGEN_IP_ADAPTER_PATH": str(root),
    },
)
assert ready["ok"] is True and ready["provider"] == "local"

try:
    build_reference_lock_plan([
        {"source": "https://example.com/person.png", "role": "identity", "strength": 1.0}
    ])
    raise AssertionError("remote reference should be rejected")
except ReferenceLockError as exc:
    assert "local reference files" in str(exc)

missing_adapter = LocalModelConfig(model_path=str(root), ip_adapter_path=str(root / "missing"))
try:
    missing_adapter.validate()
    raise AssertionError("missing adapter should be rejected")
except LocalBackendError as exc:
    assert "IP-Adapter path does not exist" in str(exc)

print(json.dumps({
    "reference_lock_primary_selection": "pass",
    "secondary_identity_preserved_truthfully": "pass",
    "reference_lock_fingerprint_deterministic": "pass",
    "identity_capability_blocked_without_adapter": "pass",
    "identity_capability_enabled_with_local_adapter": "pass",
    "remote_reference_rejected_for_offline_lock": "pass",
    "missing_local_adapter_rejected": "pass"
}, indent=2))
