from __future__ import annotations

import base64
import copy
import hashlib
import io
import json
import tempfile
import zipfile
from pathlib import Path

from skills.voicegen.module_runner import ZoeVoiceGenRunner
from zoeos_integration.module_integrity import (
    inspect_active_module_release,
    validate_module_version_contract,
)

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "modules" / "ZoeVoiceGen"
SYSTEM = json.loads((ROOT / "ZOEOS_SYSTEM_MANIFEST.json").read_text(encoding="utf-8"))
CURRENT = json.loads((MODULE / "CURRENT.json").read_text(encoding="utf-8"))

contract = validate_module_version_contract(
    SYSTEM,
    CURRENT,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert contract["compatible"] is True
assert contract["system_version"] == CURRENT["version"]
assert len(contract["fingerprint_sha256"]) == 64
assert contract == validate_module_version_contract(
    SYSTEM,
    CURRENT,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)

active = inspect_active_module_release(MODULE, CURRENT)
assert active == inspect_active_module_release(MODULE, CURRENT)
assert len(active["fingerprint_sha256"]) == 64
assert active["part_count"] > 0

with tempfile.TemporaryDirectory() as tmp:
    runner = ZoeVoiceGenRunner(Path(tmp) / "voicegen")
    health = runner.health()
    if active["runtime_ready"]:
        assert health["backend"] == "command"
        assert health["bundled_module_version"] == CURRENT["version"]
        assert health["bundled_module_error"] is None
    else:
        assert active["blockers"]
        assert health["backend"] == "none"
        assert health["ok"] is False
        assert health["bundled_module_error"] == active["blockers"][0]

# A future compatible version must not be rejected simply because old tests knew 1.2/1.3.
future_system = copy.deepcopy(SYSTEM)
future_pointer = copy.deepcopy(CURRENT)
future_system["zoevoicegen"]["project_version"] = "1.4"
future_pointer["version"] = "1.4"
future_pointer["release_path"] = "releases/v1.4"
future_pointer["archive_sha256"] = "a" * 64
future_contract = validate_module_version_contract(
    future_system,
    future_pointer,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert future_contract["compatible"] is True

# Build a valid package fixture with deliberately omitted final base64 padding.
with tempfile.TemporaryDirectory() as tmp:
    module_root = Path(tmp) / "ZoeVoiceGen"
    release = module_root / "releases" / "v1.4"
    release.mkdir(parents=True)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("ZoeVoiceGen_v1.4/backend.py", "print('ok')\n")
        zf.writestr("ZoeVoiceGen_v1.4/README.md", "fixture\n")
    archive = buffer.getvalue()
    encoded = base64.b64encode(archive).decode("ascii").rstrip("=")
    (release / "package.part00").write_text(encoded, encoding="ascii")
    pointer = {
        "module": "ZoeVoiceGen",
        "version": "1.4",
        "release_path": "releases/v1.4",
        "archive_sha256": hashlib.sha256(archive).hexdigest(),
        "archive_encoding": "base64_parts",
        "archive_parts_glob": "package.part*",
        "entrypoint": "ZoeVoiceGen_v1.4/backend.py",
    }
    valid = inspect_active_module_release(module_root, pointer)
    assert valid["runtime_ready"] is True
    assert valid["blockers"] == []
    assert valid["observed_archive_sha256"] == pointer["archive_sha256"]
    assert valid["zip_member_count"] == 2

    corrupt_pointer = dict(pointer)
    corrupt_pointer["archive_sha256"] = "0" * 64
    corrupt = inspect_active_module_release(module_root, corrupt_pointer)
    assert corrupt["runtime_ready"] is False
    assert "active_archive_checksum_mismatch" in corrupt["blockers"]

mismatch_system = copy.deepcopy(SYSTEM)
mismatch_system["zoevoicegen"]["project_version"] = "1.2"
mismatch = validate_module_version_contract(
    mismatch_system,
    CURRENT,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert mismatch["compatible"] is False
assert "system_and_active_pointer_version_mismatch" in mismatch["blockers"]

downgrade_system = copy.deepcopy(SYSTEM)
downgrade_pointer = copy.deepcopy(CURRENT)
downgrade_system["zoevoicegen"]["project_version"] = "1.1"
downgrade_pointer["version"] = "1.1"
downgrade_pointer["release_path"] = "releases/v1.1"
downgrade_pointer["archive_sha256"] = "b" * 64
downgrade = validate_module_version_contract(
    downgrade_system,
    downgrade_pointer,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert downgrade["compatible"] is False
assert "active_version_below_minimum_compatible_version" in downgrade["blockers"]

assert contract["authority"]["mode"] == "advisory_validation_only"
assert contract["authority"]["may_execute_commands"] is False
assert contract["authority"]["may_edit_files"] is False
assert contract["authority"]["may_stage_or_push"] is False
assert contract["authority"]["may_merge"] is False
assert contract["authority"]["may_promote"] is False

print(json.dumps({
    "v0302_active_pointer_matches_system_version": "pass",
    "v0302_historical_minimum_does_not_freeze_future_upgrade": "pass",
    "v0302_active_package_integrity_is_deterministic": "pass",
    "v0302_runtime_follows_integrity_gate": "pass",
    "v0302_unpadded_base64_fixture_verifies": "pass",
    "v0302_checksum_mismatch_fixture_fails_closed": "pass",
    "v0302_system_pointer_mismatch_rejected": "pass",
    "v0302_incompatible_downgrade_rejected": "pass",
    "v0302_integrity_gate_has_no_execution_authority": "pass"
}, indent=2))
