import json
import tempfile
from pathlib import Path

from skills.imagegen.local_backend import LocalBackendError, LocalModelConfig
from skills.imagegen.precision_editor import build_precision_edit_plan, resolve_edit_controls
from skills.imagegen.runner import ImageGenRequestError, ImageRequest, ReferenceImage, plan_request, request_fingerprint

root = Path(tempfile.mkdtemp())
source = root / "source.png"
mask = root / "mask.png"
identity = root / "identity.png"
style = root / "style.png"
composition = root / "composition.png"
for path, data in (
    (source, b"source"),
    (mask, b"mask"),
    (identity, b"identity"),
    (style, b"style"),
    (composition, b"composition"),
):
    path.write_bytes(data)

repair = resolve_edit_controls("repair", 0, 0)
assert repair["effective"] == {"feather_radius": 2.0, "dilate_radius": 2}
remove = resolve_edit_controls("object_remove", 1, 3)
assert remove["effective"] == {"feather_radius": 4.0, "dilate_radius": 8}
custom = resolve_edit_controls("precise", 5.5, 7)
assert custom["effective"] == {"feather_radius": 5.5, "dilate_radius": 7}

edit_plan = build_precision_edit_plan(
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    preset="object_remove",
    feather_radius=1,
    dilate_radius=3,
)
assert edit_plan["controls"]["preset"] == "object_remove"
assert edit_plan["controls"]["effective"]["dilate_radius"] == 8
assert build_precision_edit_plan(
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    preset="object_remove",
    feather_radius=1,
    dilate_radius=3,
)["fingerprint_sha256"] == edit_plan["fingerprint_sha256"]

identity_edit = ImageRequest(
    prompt="repair the face while preserving identity",
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    references=(ReferenceImage(str(identity), "identity", 1.0),),
    edit_preset="repair",
    mask_feather=3,
)
base_env = {
    "ZOEIMAGEGEN_MODEL_PATH": str(root),
    "ZOEIMAGEGEN_INPAINT_MODEL_PATH": str(root),
}
blocked_identity = plan_request(identity_edit, providers=["local"], env=base_env)
assert blocked_identity["ok"] is False
assert "identity_edit_reference" in blocked_identity["required_capabilities"]
ready_identity = plan_request(
    identity_edit,
    providers=["local"],
    env=base_env | {"ZOEIMAGEGEN_INPAINT_IP_ADAPTER_PATH": str(root)},
)
assert ready_identity["ok"] is True and ready_identity["provider"] == "local"

style_edit = ImageRequest(
    prompt="repair the marked region in the reference visual style",
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    references=(ReferenceImage(str(style), "style", 0.8),),
)
ready_style = plan_request(
    style_edit,
    providers=["local"],
    env=base_env | {"ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH": str(root)},
)
assert ready_style["ok"] is True and "style_edit_reference" in ready_style["required_capabilities"]

both_edit = ImageRequest(
    prompt="repair while keeping the person and visual style",
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    references=(
        ReferenceImage(str(identity), "identity", 1.0),
        ReferenceImage(str(style), "style", 0.7),
    ),
)
ready_both = plan_request(
    both_edit,
    providers=["local"],
    env=base_env | {
        "ZOEIMAGEGEN_INPAINT_IP_ADAPTER_PATH": str(root),
        "ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH": str(root),
    },
)
assert ready_both["ok"] is True

composition_edit = ImageRequest(
    prompt="repair using this composition",
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    references=(ReferenceImage(str(composition), "composition", 1.0),),
)
composition_block = plan_request(
    composition_edit,
    providers=["local"],
    env=base_env | {
        "ZOEIMAGEGEN_CONTROLNET_PATH": str(root),
        "ZOEIMAGEGEN_CONTROLNET_PIPELINE_CLASS": "StableDiffusionControlNetPipeline",
    },
)
assert composition_block["ok"] is False
assert "composition_edit_reference" in composition_block["required_capabilities"]

same_request = ImageRequest(
    prompt="remove the marked object",
    mode="inpaint",
    source_image=str(source),
    mask_image=str(mask),
    edit_preset="object_remove",
    mask_feather=1,
    mask_dilate=3,
)
assert request_fingerprint(same_request) == request_fingerprint(same_request)

try:
    ImageRequest(
        prompt="extend",
        mode="outpaint",
        source_image=str(source),
        edit_preset="object_remove",
    ).normalized()
    raise AssertionError("object removal should require an inpaint mask")
except ImageGenRequestError as exc:
    assert "requires inpaint" in str(exc)

try:
    LocalModelConfig(
        model_path=str(root),
        inpaint_ip_adapter_path=str(root),
    ).validate()
    raise AssertionError("editor identity adapter should require inpaint model")
except LocalBackendError as exc:
    assert "INPAINT_MODEL_PATH" in str(exc)

print(json.dumps({
    "v070_mask_feather_dilate_controls": "pass",
    "v070_repair_preset": "pass",
    "v070_object_remove_preset": "pass",
    "v070_precision_plan_deterministic": "pass",
    "v070_identity_edit_capability_truthful": "pass",
    "v070_style_edit_capability_truthful": "pass",
    "v070_identity_style_edit_combination": "pass",
    "v070_composition_edit_not_falsely_advertised": "pass",
    "v070_request_fingerprint_deterministic": "pass",
    "v070_editor_adapter_requires_inpaint_model": "pass"
}, indent=2))
