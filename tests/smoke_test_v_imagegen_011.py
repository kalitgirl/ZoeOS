import json
import tempfile
from pathlib import Path

from skills.imagegen.tattoo_detailing import (
    TattooDetailError,
    build_tattoo_detail_plan,
    build_tattoo_detail_prompt,
    normalize_tattoo_targets,
    tattoo_detail_seed,
    tattoo_detail_status,
    tattoo_editor_references,
    tattoo_reference_entry,
)

root = Path(tempfile.mkdtemp())
ref = root / "tattoo.png"
ref.write_bytes(b"reference")

prompt = build_tattoo_detail_prompt("geometric fox tattoo", "portrait at a DJ booth")
assert "matches the supplied tattoo reference" in prompt
assert "Do not invent extra tattoo marks" in prompt
assert "geometric fox tattoo" in prompt

plan = build_tattoo_detail_plan([
    {"reference_source": str(ref), "bbox": [10, 12, 30, 34], "description": "geometric fox tattoo"}
], "portrait at a DJ booth")
assert plan["execution"] == "sequential_targeted_v1_inpaint_verify_retry"
assert plan["identity_references_preserved"] is True
assert plan["targets"][0]["tattoo_reference_strength"] == 1.0
assert plan["verification"]["fail_closed_exactness_claim"] is True
assert len(plan["fingerprint_sha256"]) == 64
assert build_tattoo_detail_plan([
    {"reference_source": str(ref), "bbox": [10, 12, 30, 34], "description": "geometric fox tattoo"}
], "portrait at a DJ booth")["fingerprint_sha256"] == plan["fingerprint_sha256"]

normalized = normalize_tattoo_targets([
    {"reference_source": str(ref), "bbox": [10, 12, 30, 34], "description": "geometric fox tattoo"}
])
assert normalized[0]["reference_source"] == str(ref.resolve())
assert normalized[0]["bbox"] == [10, 12, 30, 34]

entry = tattoo_reference_entry(normalized[0], 2)
assert entry["source"] == str(ref.resolve())
assert entry["strength"] == 1.0 and entry["fusion_weight"] == 1.0 and entry["index"] == 10002

identity_refs = [{"source": "identity-a", "strength": 0.8}, {"source": "identity-b", "strength": 0.6}]
style_refs = [{"source": "style-a", "strength": 0.2}]
identities, styles = tattoo_editor_references(normalized[0], 0, identity_refs, style_refs)
assert identities == identity_refs
assert len(styles) == 2
assert styles[0] == style_refs[0]
assert styles[-1]["source"] == str(ref.resolve()) and styles[-1]["strength"] == 1.0
assert tattoo_detail_seed(7, 0) == 2007
assert tattoo_detail_seed(7, 3) == 2010
assert tattoo_detail_seed(None, 3) is None

status = tattoo_detail_status(env={"ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root)})
assert status["ready"] is False and "STYLE_ADAPTER" in status["blockers"][0]
configured = tattoo_detail_status(env={"ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root), "ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH": str(root)})
assert configured["preserves_identity_references"] is True
assert all("STYLE_ADAPTER" not in blocker for blocker in configured["blockers"])
assert "similarity_verifier" in configured
assert configured["ready"] == configured["similarity_verifier"]["ready"]

try:
    normalize_tattoo_targets([{"reference_source": str(ref), "bbox": [0, 0, 0, 5]}])
    raise AssertionError("invalid bbox should fail")
except TattooDetailError as exc:
    assert "positive area" in str(exc)

print(json.dumps({
    "v101_tattoo_exactness_prompt": "pass",
    "v101_tattoo_plan_deterministic": "pass",
    "v101_tattoo_region_required": "pass",
    "v101_identity_references_preserved": "pass",
    "v101_tattoo_reference_full_strength": "pass",
    "v101_tattoo_seed_progression": "pass",
    "v101_tattoo_runtime_fail_closed": "pass",
    "v101_invalid_tattoo_bbox_rejected": "pass"
}, indent=2))
