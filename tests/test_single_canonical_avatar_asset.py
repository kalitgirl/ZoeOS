from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "zoeos_ui" / "assets"
INDEX = (ROOT / "zoeos_ui" / "web" / "index.html").read_text(encoding="utf-8")
RIG = (ROOT / "zoeos_ui" / "web" / "rig.js").read_text(encoding="utf-8")
MANIFEST = (ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8")


def test_single_canonical_avatar_file_is_the_runtime_asset():
    avatar = ASSETS / "zoe_body.svg"
    assert avatar.exists()
    text = avatar.read_text(encoding="utf-8")
    assert "Canonical Zoe" in text
    assert "data:image/jpeg;base64," in text


def test_obsolete_avatar_fragments_are_removed():
    assert not (ASSETS / "zoe_right_arm.svg").exists()
    assert not (ASSETS / "zoe_canonical.svg").exists()


def test_runtime_still_points_to_the_single_canonical_asset():
    assert '/assets/zoe_body.svg' in INDEX
    assert RIG.count('/assets/zoe_body.svg') >= 2
    assert 'zoeos_ui/assets/zoe_body.svg' in MANIFEST


def test_no_avatar_picker_is_present():
    lowered = INDEX.lower()
    assert 'avatar picker' not in lowered
    assert 'avatar selector' not in lowered
    assert 'choose avatar' not in lowered
