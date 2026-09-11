import json
import tempfile
from pathlib import Path

from skills.imagegen.local_backend import LocalBackendError, LocalModelConfig
from skills.imagegen.precision_editor import PrecisionEditError, build_precision_edit_plan
from skills.imagegen.runner import ImageGenRequestError, ImageRequest, ReferenceImage, plan_request

root = Path(tempfile.mkdtemp())
source = root / "source.png"
mask = root / "mask.png"
source.write_bytes(b"source")
mask.write_bytes(b"mask")

inpaint_plan = build_precision_edit_plan(
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
)
assert inpaint_plan["schema"] == "zoeos.imagegen.precision-edit.v1"
assert inpaint_plan["mask_semantics"] == {"white": "regenerate", "black": "preserve"}
assert inpaint_plan["network_required"] is False
assert build_precision_edit_plan(mode="inpaint", source_image=str(source), mask_image=str(mask))["fingerprint_sha256"] == inpaint_plan["fingerprint_sha256"]

inpaint_request = ImageRequest(
    prompt="replace the marked object with a flower",
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
)
blocked = plan_request(
    inpaint_request,
    providers=["local"],
    env={"ZOEIMAGEGEN_MODEL_PATH": str(root)},
)
assert blocked["ok"] is False and "inpaint" in blocked["required_capabilities"]
ready = plan_request(
    inpaint_request,
    providers=["local"],
    env={"ZOEIMAGEGEN_MODEL_PATH": str(root), "ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root)},
)
assert ready["ok"] is True and ready["provider"] == "local"

outpaint_request = ImageRequest(
    prompt="continue the scene naturally beyond the frame",
    mode="outpaint",
    source_image=str(source),
    width=1536,
    height=1024,
)
out_ready = plan_request(
    outpaint_request,
    providers=["local"],
    env={"ZOEIMAGEGEN_MODEL_PATH": str(root), "ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root)},
)
assert out_ready["ok"] is True and "outpaint" in out_ready["required_capabilities"]
out_plan = build_precision_edit_plan(mode="outpaint", source_image=str(source), target_width=1536, target_height=1024)
assert out_plan["placement"] == "center" and out_plan["mask_image"] is None

reference_edit = ImageRequest(
    prompt="repair the marked face while keeping identity",
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    references=(ReferenceImage(str(source), "identity", 1.0),),
)
reference_block = plan_request(
    reference_edit,
    providers=["local"],
    env={
        "ZOEIMAGEGEN_MODEL_PATH": str(root),
        "ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root),
        "ZOEIMAGEGEN_IP_ADAPTER_PATH": str(root),
    },
)
assert reference_block["ok"] is False and "reference_editing" in reference_block["required_capabilities"]

try:
    ImageRequest(
        prompt="extend",
        mode="outpaint",
        source_image=str(source),
        mask_image=str(mask),
    ).normalized()
    raise AssertionError("outpaint should reject a user mask in v0.6")
except ImageGenRequestError as exc:
    assert "builds its mask automatically" in str(exc)

try:
    build_precision_edit_plan(mode="inpaint", source_image="https://example.com/x.png", mask_image=str(mask))
    raise AssertionError("remote edit source should be rejected")
except PrecisionEditError as exc:
    assert "local file" in str(exc)

try:
    LocalModelConfig(model_path=str(root), inpaint_model_path=str(root / "missing")).validate()
    raise AssertionError("missing inpaint model should be rejected")
except LocalBackendError as exc:
    assert "inpaint model path does not exist" in str(exc)

print(json.dumps({
    "v060_precision_edit_plan_deterministic": "pass",
    "v060_mask_semantics_explicit": "pass",
    "v060_inpaint_capability_truthful": "pass",
    "v060_outpaint_capability_truthful": "pass",
    "v060_reference_editing_not_falsely_advertised": "pass",
    "v060_outpaint_mask_auto_generated_contract": "pass",
    "v060_remote_edit_inputs_rejected": "pass",
    "v060_missing_inpaint_model_rejected": "pass"
}, indent=2))
