from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'zoeos_ui/web/app.js').read_text()
CSS = (ROOT / 'zoeos_ui/web/persistent-presence.css').read_text()
INDEX = (ROOT / 'zoeos_ui/web/index.html').read_text()


def test_presence_contract_is_loaded():
    assert '/web/persistent-presence.css' in INDEX
    assert 'window.ZoePresence' in APP


def test_every_primary_view_has_presence_policy():
    for view in ('home', 'projects', 'creations', 'memory', 'tools', 'settings'):
        assert f'{view}:' in APP


def test_secondary_views_use_compact_overlay_not_hide():
    assert "stage.classList.add('presence-overlay')" in APP
    assert '.stage.presence-overlay .avatar' in CSS
    assert 'pointer-events: auto' in CSS


def test_mobile_safe_area_is_accounted_for():
    assert '@media (max-width: 760px)' in CSS
    assert 'safe-area-inset-right' in CSS
    assert 'safe-area-inset-bottom' in CSS


def test_modal_collision_avoidance_exists():
    assert 'MutationObserver' in APP
    assert 'keepZoeClearOf' in APP
    assert '[role=dialog]' in APP


def test_runtime_visibility_probe_exists():
    assert 'isVisible:' in APP
    assert 'getBoundingClientRect()' in APP
