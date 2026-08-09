import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.avatar_activity import AvatarActivityController

avatar = AvatarActivityController()
capabilities = avatar.capabilities()
for event in ["wave", "point", "stretch", "hair_play", "look_around", "boot_tap", "private_smile"]:
    assert event in capabilities["events"], event
for anchor in ["center", "left", "right", "edge_perch", "sidebar_lean", "safe_corner"]:
    assert anchor in capabilities["anchors"], anchor

assert avatar.on_event("flirty").gesture == "flirty"
assert avatar.on_event("stretch").gesture == "stretch"
assert avatar.on_event("hair_play").gesture == "hair_play"
assert avatar.on_event("look_around").gesture == "look_around"
assert avatar.on_event("boot_tap").gesture == "boot_tap"
assert avatar.on_event("tool_started", source_kind="files", active=True).prop is None
assert avatar.on_event("tool_started", source_kind="web", active=True).prop == "smartphone"
assert avatar.on_event("tool_completed", source_kind="web").prop is None

manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
version = tuple(int(part) for part in manifest["version"].split("."))
assert version >= (0, 8, 2)
assert manifest["product_model"] == "single_app_single_chatbox"
assert manifest["interface"]["avatar_always_present"] is True
assert manifest["interface"]["avatar_renderer"] == "canonical_webgl_mesh_runtime"
assert manifest["visual_runtime"]["renderer"] == "webgl_mesh_deformation"
assert manifest["visual_runtime"]["deforms_canonical_texture"] is True
assert manifest["visual_runtime"]["static_fallback"] is True
assert manifest["visual_runtime"]["mesh"] == {"columns": 20, "rows": 36}
assert manifest["internet"]["fake_search_animation_forbidden"] is True
assert manifest["extensibility"]["mechanism"] == "auto_discovered_skill_manifests"
assert manifest["extensibility"]["central_registry_edit_required"] is False

required = [
    "zoeos_ui/web/rig.js",
    "zoeos_ui/web/rig.css",
    "zoeos_ui/web/rig-status.js",
    "zoeos_ui/web/index.html",
    "zoeos_ui/assets/zoe_body.svg",
]
for relative in required:
    assert (ROOT / relative).exists(), relative

rig = (ROOT / "zoeos_ui/web/rig.js").read_text()
index = (ROOT / "zoeos_ui/web/index.html").read_text()
rig_css = (ROOT / "zoeos_ui/web/rig.css").read_text()

for token in [
    "getContext('webgl'",
    "const columns = 20",
    "const rows = 36",
    "classOn('walking')",
    "classOn('g-wave')",
    "classOn('g-celebrate')",
    "classOn('g-hair_play')",
    "prefers-reduced-motion",
    "/assets/zoe_body.svg",
]:
    assert token in rig, token

assert 'id="zoeCanvas"' in index
assert '/web/rig.css' in index
assert '/web/rig.js' in index
assert '/web/rig-status.js' in index
assert '.avatar.rig-ready .zoe-body' in rig_css
assert 'static-fallback' in rig_css

print(json.dumps({
    "v082_mesh_renderer_contract": "pass",
    "v082_canonical_texture_deformation": "pass",
    "v082_joint_region_motion": "pass",
    "v082_extended_gesture_contract": "pass",
    "v082_webgl_static_fallback": "pass",
    "v082_reduced_motion_support": "pass",
    "v082_real_web_phone_rule_preserved": "pass",
    "v080_skill_discovery_preserved": "pass"
}, indent=2))
