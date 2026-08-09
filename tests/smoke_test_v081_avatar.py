import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_ui.runtime import ZoeVisualRuntime


avatar = AvatarActivityController()
assert avatar.current.to_dict()["state"] == "idle"
assert avatar.on_event("wave").gesture == "wave"
assert avatar.on_event("move", anchor="left").anchor == "left"
assert avatar.on_event("speak_started").speaking is True
assert avatar.on_event("speak_finished").speaking is False
assert avatar.on_event("emotion", emotion="playful", intensity=0.8).emotion == "playful"
assert avatar.on_event("tool_started", source_kind="web", active=True).prop == "smartphone"
assert avatar.on_event("tool_completed", source_kind="web").prop is None
assert avatar.on_event("tool_started", source_kind="files", active=True).prop is None

runtime = ZoeVisualRuntime(avatar)
reply = runtime.chat("hello Zoe, wave")
assert reply["ok"] and reply["avatar"]["gesture"] == "wave"
assert runtime.chat("think about this")["avatar"]["gesture"] == "thinking"
assert runtime.chat("")["ok"] is False
assert len(runtime.snapshot()["messages"]) == 4

required = [
    "zoeos_ui/web/index.html",
    "zoeos_ui/web/styles.css",
    "zoeos_ui/web/persistence.css",
    "zoeos_ui/web/app.js",
    "zoeos_ui/assets/zoe_body.svg",
    "character/ZoeOS_Character_Master_v1.0.md",
    "character/ZoeOS_Character_Manifest_v1.0.json",
    "docs/architecture/AVATAR_RUNTIME.md",
    "run_zoeos.py",
]
for relative in required:
    assert (ROOT / relative).exists(), relative

manifest = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
version = tuple(int(part) for part in manifest["version"].split(".")[:3])
assert version >= (0, 8, 1)
assert manifest["interface"]["avatar_always_present"] is True
assert manifest["interface"]["visual_shell"] == "zoeos_ui"
assert manifest["internet"]["fake_search_animation_forbidden"] is True
assert manifest["extensibility"]["mechanism"] == "auto_discovered_skill_manifests"
assert manifest["extensibility"]["central_registry_edit_required"] is False
assert manifest["character"]["identity_lock_required"] is True

html = (ROOT / "zoeos_ui/web/index.html").read_text()
js = (ROOT / "zoeos_ui/web/app.js").read_text()
css = (ROOT / "zoeos_ui/web/persistence.css").read_text()
assert 'id="chatForm"' in html
assert 'id="zoeAvatar"' in html
assert "homeView.classList.add('secondary-mode')" in js
assert ".dashboard.secondary-mode .avatar" in css

print(json.dumps({
    "v081_avatar_state_machine": "pass",
    "v081_safe_anchor_contract": "pass",
    "v081_speech_state_contract": "pass",
    "v081_real_web_phone_only": "pass",
    "v081_single_chatbox_shell": "pass",
    "v081_zoe_persists_across_workspaces": "pass",
    "v081_character_identity_assets": "pass",
    "v080_skill_discovery_preserved": "pass"
}, indent=2))
