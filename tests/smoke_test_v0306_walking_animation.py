from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rig_css = (ROOT / "zoeos_ui/web/rig.css").read_text(encoding="utf-8")
rig_js = (ROOT / "zoeos_ui/web/rig.js").read_text(encoding="utf-8")
app_js = (ROOT / "zoeos_ui/web/app.js").read_text(encoding="utf-8")
styles = (ROOT / "zoeos_ui/web/styles.css").read_text(encoding="utf-8")

# WebGL walking must be driven by the mesh rig, not a second transform animation
# on the avatar container. The old container bob compounded the mesh body bob and
# made Zoe visibly bounce while crossing between anchors.
assert ".avatar.rig-ready.walking" in rig_css
block = rig_css.split(".avatar.rig-ready.walking", 1)[1].split("}", 1)[0]
assert "animation: none" in block
assert "walkRigBob" not in block

# The actual gait remains active inside the mesh deformation runtime.
assert "classOn('walking')" in rig_js
assert "state.leftLeg = stride" in rig_js
assert "state.rightLeg = -stride" in rig_js
assert "state.leftArm = -stride" in rig_js
assert "state.rightArm = stride" in rig_js

# Locomotion across safe anchors remains a real left/top transition and the
# walking state still brackets that movement.
assert "transition: left 1.05s" in styles
assert "avatar.classList.add('walking')" in app_js
assert "avatar.classList.remove('walking')" in app_js

# Reduced-motion behavior remains present.
assert "prefers-reduced-motion: reduce" in rig_css

print("v0306_rig_walking_has_single_motion_owner=pass")
print("v0306_mesh_gait_preserved=pass")
print("v0306_anchor_locomotion_preserved=pass")
print("v0306_reduced_motion_preserved=pass")
