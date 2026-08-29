import json
import tempfile
from pathlib import Path

from zoeos_integration.version_pin_drift import scan_version_pin_drift

ROOT = Path(__file__).resolve().parents[1]

actual_a = scan_version_pin_drift(ROOT)
actual_b = scan_version_pin_drift(ROOT)
assert actual_a == actual_b
assert actual_a["active_version"] == "1.3"
assert actual_a["clean_for_compatible_upgrade_planning"] is True
assert actual_a["stale_exact_pins"] == []
assert actual_a["parse_errors"] == []
assert len(actual_a["fingerprint_sha256"]) == 64


def make_fixture(source: str) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "modules/ZoeVoiceGen/releases/v1.3").mkdir(parents=True)
    (root / "modules/ZoeVoiceGen/releases/v1.3/package.part00").write_text("part", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests/test_version.py").write_text(source, encoding="utf-8")
    (root / "ZOEOS_SYSTEM_MANIFEST.json").write_text(
        json.dumps({"zoevoicegen": {"project_version": "1.3"}}), encoding="utf-8"
    )
    (root / "modules/ZoeVoiceGen/CURRENT.json").write_text(
        json.dumps({
            "schema_version": 1,
            "module": "ZoeVoiceGen",
            "version": "1.3",
            "release_path": "releases/v1.3",
            "archive_sha256": "a" * 64,
            "archive_parts_glob": "package.part*",
            "entrypoint": "ZoeVoiceGen_v1.3/backend.py"
        }),
        encoding="utf-8",
    )
    return root

stale = scan_version_pin_drift(make_fixture('manifest["project_version"] == "1.2"\n'))
assert stale["clean_for_compatible_upgrade_planning"] is False
assert len(stale["stale_exact_pins"]) == 1
assert stale["stale_exact_pins"][0]["pinned_version"] == "1.2"
assert stale["upgrade_blockers"][0].startswith("stale_exact_version_pin:")

minimum = scan_version_pin_drift(make_fixture('manifest["project_version"] >= "1.2"\n'))
assert minimum["clean_for_compatible_upgrade_planning"] is True
assert minimum["stale_exact_pins"] == []

broken = scan_version_pin_drift(make_fixture('def broken(:\n'))
assert broken["clean_for_compatible_upgrade_planning"] is False
assert len(broken["parse_errors"]) == 1
assert broken["upgrade_blockers"][0].startswith("unparseable_test:")

current = scan_version_pin_drift(make_fixture('manifest["project_version"] == "1.3"\n'))
assert current["clean_for_compatible_upgrade_planning"] is True
assert len(current["current_exact_pins"]) == 1
assert current["current_exact_pins"][0]["pinned_version"] == "1.3"

assert actual_a["authority"]["mode"] == "advisory_inspection_only"
assert actual_a["authority"]["may_execute_commands"] is False
assert actual_a["authority"]["may_edit_files"] is False
assert actual_a["authority"]["may_stage_or_push"] is False
assert actual_a["authority"]["may_merge"] is False
assert actual_a["authority"]["may_promote"] is False

print(json.dumps({
    "v0303_current_repo_has_no_stale_exact_voice_version_pins": "pass",
    "v0303_stale_exact_pin_detected": "pass",
    "v0303_minimum_version_assertion_not_flagged": "pass",
    "v0303_unparseable_test_blocks_scan": "pass",
    "v0303_current_exact_pin_classified_without_blocking": "pass",
    "v0303_scanner_deterministic": "pass",
    "v0303_scanner_has_no_execution_authority": "pass"
}, indent=2))
