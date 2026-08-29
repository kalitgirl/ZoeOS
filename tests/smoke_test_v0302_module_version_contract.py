import copy
import hashlib
import json
import tempfile
from pathlib import Path

from skills.voicegen.module_runner import ZoeVoiceGenRunner, _decode_base64_parts
from skills.voicegen.package_repair import extract_verified_package
from zoeos_integration.module_version_contract import validate_module_version_contract

root = Path(__file__).resolve().parents[1]
module_root = root / "modules" / "ZoeVoiceGen"
system = json.loads((root / "ZOEOS_SYSTEM_MANIFEST.json").read_text())
current = json.loads((module_root / "CURRENT.json").read_text())

report = validate_module_version_contract(
    system,
    current,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert report["compatible"] is True
assert report["system_version"] == "1.3.1"
assert report["active_pointer_version"] == "1.3.1"
assert report["blockers"] == []
assert len(report["fingerprint_sha256"]) == 64

release = module_root / current["release_path"]
parts = sorted(release.glob(current["archive_parts_glob"]))
assert parts, ("active_module_release_parts_missing", release)
archive = _decode_base64_parts(parts)
actual_archive_sha = hashlib.sha256(archive).hexdigest()
assert actual_archive_sha == current["archive_sha256"], (
    "active_module_archive_checksum_mismatch",
    actual_archive_sha,
    current["archive_sha256"],
)

with tempfile.TemporaryDirectory() as tmp:
    extracted = Path(tmp) / "extracted"
    extraction = extract_verified_package(archive, extracted)
    assert extraction["mode"] == current["archive_format"]
    assert extraction["member_count"] > 0
    assert (extracted / current["entrypoint"]).exists(), "active_module_entrypoint_missing_after_repair"

with tempfile.TemporaryDirectory() as tmp:
    runner = ZoeVoiceGenRunner(Path(tmp) / "voicegen")
    runtime_health = runner.health()
    assert runtime_health["bundled_module_version"] == current["version"], (
        "active_module_runtime_resolution_failed",
        runtime_health,
    )
    assert runtime_health["bundled_backend"], ("active_module_backend_missing", runtime_health)
    assert Path(runtime_health["bundled_backend"]).exists()
    assert runtime_health["backend"] == "command"
    assert runtime_health["bundled_module_error"] is None
    assert runtime_health["bundled_module_archive_mode"] == current["archive_format"]

repeat = validate_module_version_contract(
    system,
    current,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert repeat == report

future_system = copy.deepcopy(system)
future_pointer = copy.deepcopy(current)
future_system["zoevoicegen"]["project_version"] = "1.4"
future_pointer["version"] = "1.4"
future_pointer["release_path"] = "releases/v1.4"
future_pointer["archive_sha256"] = "a" * 64
future = validate_module_version_contract(
    future_system,
    future_pointer,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert future["compatible"] is True

mismatch = copy.deepcopy(future_system)
mismatch["zoevoicegen"]["project_version"] = "1.3.1"
report_mismatch = validate_module_version_contract(
    mismatch,
    future_pointer,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert report_mismatch["compatible"] is False
assert "system_and_active_pointer_version_mismatch" in report_mismatch["blockers"]

downgrade_system = copy.deepcopy(system)
downgrade_pointer = copy.deepcopy(current)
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

bad_path = copy.deepcopy(current)
bad_path["release_path"] = "releases/v9.9"
path_report = validate_module_version_contract(
    system,
    bad_path,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert path_report["compatible"] is False
assert "active_pointer_release_path_mismatch" in path_report["blockers"]

bad_sha = copy.deepcopy(current)
bad_sha["archive_sha256"] = "not-a-checksum"
sha_report = validate_module_version_contract(
    system,
    bad_sha,
    system_key="zoevoicegen",
    module_name="ZoeVoiceGen",
    minimum_compatible_version="1.2",
)
assert sha_report["compatible"] is False
assert "active_pointer_archive_sha256_invalid" in sha_report["blockers"]

assert report["authority"]["mode"] == "advisory_validation_only"
assert report["authority"]["may_execute_commands"] is False
assert report["authority"]["may_edit_files"] is False
assert report["authority"]["may_stage_or_push"] is False
assert report["authority"]["may_merge"] is False
assert report["authority"]["may_promote"] is False

print(json.dumps({
    "v0302_current_zoevoicegen_contract_valid": "pass",
    "v0302_active_release_bytes_match_pointer_checksum": "pass",
    "v0302_active_release_repair_crc_valid": "pass",
    "v0302_active_release_runtime_extracts": "pass",
    "v0302_unpadded_base64_parts_decode_safely": "pass",
    "v0302_future_compatible_upgrade_not_frozen": "pass",
    "v0302_system_pointer_mismatch_rejected": "pass",
    "v0302_incompatible_downgrade_rejected": "pass",
    "v0302_release_path_drift_rejected": "pass",
    "v0302_archive_checksum_shape_enforced": "pass",
    "v0302_contract_deterministic": "pass",
    "v0302_contract_has_no_execution_authority": "pass"
}, indent=2))
