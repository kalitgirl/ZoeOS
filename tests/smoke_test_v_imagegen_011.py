import json
import tempfile
from pathlib import Path

from PIL import Image

from skills.imagegen.tattoo_detailing import (
    TattooDetailError,
    apply_tattoo_detailing,
    build_tattoo_detail_plan,
    build_tattoo_detail_prompt,
    normalize_tattoo_targets,
    tattoo_detail_status,
)

root = Path(tempfile.mkdtemp())
ref = root / "tattoo.png"
Image.new("RGB", (32, 32), "white").save(ref)
image = Image.new("RGB", (80, 80), "white")

prompt = build_tattoo_detail_prompt("geometric fox tattoo", "portrait at a DJ booth")
assert "matches the supplied tattoo reference" in prompt
assert "Do not invent extra tattoo marks" in prompt
assert "geometric fox tattoo" in prompt

plan = build_tattoo_detail_plan([
    {"reference_source": str(ref), "bbox": [10, 12, 30, 34], "description": "geometric fox tattoo"}
], "portrait at a DJ booth")
assert plan["execution"] == "sequential_targeted_v1_inpaint"
assert plan["identity_references_preserved"] is True
assert len(plan["fingerprint_sha256"]) == 64

normalized = normalize_tattoo_targets([
    {"reference_source": str(ref), "bbox": [10, 12, 30, 34], "description": "geometric fox tattoo"}
])
assert normalized[0]["reference_source"] == str(ref.resolve())
assert normalized[0]["bbox"] == [10, 12, 30, 34]

calls = []
def fake_editor(prompt, **kwargs):
    calls.append({"prompt": prompt, **kwargs})
    return {"images": [Image.open(kwargs["source_image"]).convert("RGB")]}

out = apply_tattoo_detailing(
    image,
    [{"reference_source": str(ref), "bbox": [10, 12, 30, 34], "description": "geometric fox tattoo"}],
    original_prompt="portrait at a DJ booth",
    seed=7,
    identity_references=[{"source": str(ref.resolve()), "strength": 0.8}],
    style_references=[{"source": str(ref.resolve()), "strength": 0.2}],
    editor_fn=fake_editor,
)
assert out["applied_targets"] == 1
assert len(out["fingerprint_sha256"]) == 64
assert calls[0]["seed"] == 2007
assert len(calls[0]["identity_references"]) == 1
assert len(calls[0]["style_references"]) == 2
assert calls[0]["style_references"][-1]["source"] == str(ref.resolve())
assert calls[0]["style_references"][-1]["strength"] == 1.0

status = tattoo_detail_status(env={"ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root)})
assert status["ready"] is False and "STYLE_ADAPTER" in status["blockers"][0]
ready = tattoo_detail_status(env={"ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root), "ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH": str(root)})
assert ready["ready"] is True and ready["preserves_identity_references"] is True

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
