import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_ui.runtime import ZoeVisualRuntime


a = AvatarActivityController()
assert a.current.to_dict()["state"] == "idle"
assert a.on_event("wave").gesture == "wave"
assert a.on_event("move", anchor="left").anchor == "left"
assert a.on_event("speak_started").speaking is True
assert a.on_event("speak_finished").speaking is False
assert a.on_event("tool_started", source_kind="web", active=True).prop == "smartphone"
assert a.on_event("tool_completed", source_kind="web").prop is None

r = ZoeVisualRuntime(a)
x = r.chat("hello Zoe, wave")
assert x["ok"] and x["avatar"]["gesture"] == "wave"
assert r.chat("think about this")["avatar"]["gesture"] == "thinking"
assert len(r.snapshot()["messages"]) == 4

for rel in [
    "zoeos_ui/web/index.html",
    "zoeos_ui/web/styles.css",
    "zoeos_ui/web/app.js",
    "zoeos_ui/assets/zoe_body.svg",
    "zoeos_ui/assets/zoe_right_arm.svg",
    "character/ZoeOS_Character_Master_v1.0.md",
    "character/ZoeOS_Character_Manifest_v1.0.json",
]:
    assert (ROOT / rel).exists(), rel

manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
assert manifest["interface"]["avatar_always_present"] is True
print(json.dumps({
    "avatar_state_machine":"pass",
    "walking_anchor_contract":"pass",
    "speech_state_contract":"pass",
    "real_web_phone_rule":"pass",
    "single_chatbox_visual_shell":"pass",
    "canonical_character_assets":"pass"
}, indent=2))
