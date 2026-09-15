import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
index = (ROOT / 'zoeos_ui/web/index.html').read_text()
css = (ROOT / 'zoeos_ui/web/neon-dashboard.css').read_text()
js = (ROOT / 'zoeos_ui/web/neon-dashboard.js').read_text()

required_ids = [
    'zoeStage', 'zoeAvatar', 'zoeCanvas', 'speechBubble', 'avatarState',
    'anchorState', 'rigState', 'moodText', 'zoeQuote', 'zoeActivity',
    'chatForm', 'chatInput', 'micBtn', 'heartBtn', 'randomGestureBtn',
]
for element_id in required_ids:
    assert f'id="{element_id}"' in index, element_id

for token in [
    'Calendar', 'Tasks', 'System Status', 'Music', "Zoe’s Notes",
    'Chat with Zoe', "Zoe’s Mood Right Now", "Zoe’s Wardrobe",
    'Quick Actions', '/assets/zoe_body.svg', '/web/neon-dashboard.css',
    '/web/neon-dashboard.js',
]:
    assert token in index, token

for token in ['.neon-dashboard', '.neon-stage', '.mood-card', '.wardrobe-card', '.neon-chatbox']:
    assert token in css, token

for token in ['data-mood', 'selectOutfit', '/api/avatar/event', 'wardrobeCycle']:
    assert token in js, token

manifest = json.loads((ROOT / 'character/ZoeOS_Character_Manifest_v1.0.json').read_text())
assert manifest['canonical_rules']['always_visible_in_main_ui'] is True
assert manifest['canonical_rules']['identity_locked_not_styling'] is True
assert manifest['wardrobe_system']['persistent_state'] is True

print(json.dumps({
    'v010_neon_dashboard_structure': 'pass',
    'v010_existing_avatar_contract_preserved': 'pass',
    'v010_character_identity_lock_preserved': 'pass',
    'v010_mood_and_wardrobe_surfaces': 'pass',
}, indent=2))
