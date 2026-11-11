import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "zoeos_ui" / "web"
ASSETS = ROOT / "zoeos_ui" / "assets"

index = (WEB / "index.html").read_text()
app = (WEB / "app.js").read_text()
integration = (WEB / "integrated-rig.js").read_text()
manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())

for path in [
    WEB / "room-navigation.js",
    WEB / "room-motion.js",
    WEB / "gait-pose.js",
    WEB / "character-renderer.js",
    WEB / "presence-layout.js",
    WEB / "integrated-rig.js",
    ASSETS / "zoe-turnaround.png",
    ASSETS / "zoe-turnaround.provenance.json",
]:
    assert path.is_file(), path

script_order = [
    "/web/room-navigation.js",
    "/web/room-motion.js",
    "/web/gait-pose.js",
    "/web/character-renderer.js",
    "/web/presence-layout.js",
    "/web/integrated-rig.js",
    "/web/app.js",
    "/web/rig.js",
]
offsets = [index.index(item) for item in script_order]
assert offsets == sorted(offsets)
assert 'id="zoeWorldCanvas"' in index
assert 'id="zoeTurnaroundAtlas"' in index
assert "window.ZoeMotionRig.moveTo(chosen)" in app
assert "window.ZoeMotionRig.setFaceViewer(value, source)" in app
assert "window.ZoeMotionRig.screenToRoom" in app
assert "window.ZoeCharacter.unproject" in integration
assert "requestAnimationFrame(frame)" in integration
assert "prefers-reduced-motion: reduce" in integration
assert "motion.update(dt" in integration
assert "gait.update(dt" in integration
assert "activity = avatar.classList.contains('g-phone') ? 'phone' : 'none'" in integration
# The painted room's motion contract remains, but v5.10 now owns the visual
# canvas. Its old renderer is a recovery fallback, not the primary avatar.
assert manifest["interface"]["preferred_avatar_renderer"] == "zoe_v510_source_art_canvas_primary"
assert manifest["interface"]["primary_avatar_source"] == "zoeos_ui/assets/zoe-v510-primary.html"
assert manifest["interface"]["avatar_renderer_fallback"] == "painted_2d_room_runtime_v0.4.2_recovery_only"
assert "/web/zoe-v510-primary.js" in index
assert "if (!window.ZoeV510PrimaryReady)" in integration
assert manifest["visual_runtime"]["foot_contact"] == "world_space_planted_endpoints"
assert manifest["internet"]["fake_search_animation_forbidden"] is True

print(json.dumps({
    "painted_room_modules_integrated": "pass",
    "single_loop_contract": "pass",
    "semantic_app_bridge": "pass",
    "interaction_attention": "pass",
    "real_web_phone_rule_preserved": "pass",
    "legacy_fallback_preserved": "pass",
}, indent=2))
