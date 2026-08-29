import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.project_state_snapshot import ProjectStateSnapshot
from zoeos_integration.module_version_contract import validate_module_version_contract

tmp=Path(tempfile.mkdtemp())
(tmp/"README.md").write_text("alpha")
(tmp/"POLICY.json").write_text('{"ok":true}')
snapper=ProjectStateSnapshot(tmp)
snap=snapper.capture(["README.md","POLICY.json","MISSING.json"],system_version="0.26.0")

assert snap["schema_version"]==1
assert snap["system_version"]=="0.26.0"
assert set(snap["files"])=={"README.md","POLICY.json"}
assert snap["missing"]==["MISSING.json"]
assert len(snap["fingerprint"])==64
assert "alpha" not in json.dumps(snap)
assert snapper.compare(snap).ok

(tmp/"README.md").write_text("beta")
drift=snapper.compare(snap)
assert not drift.ok and drift.changed==("README.md",)

(tmp/"README.md").write_text("alpha")
(tmp/"POLICY.json").unlink()
missing=snapper.compare(snap)
assert not missing.ok and missing.missing==("POLICY.json",)

(tmp/"POLICY.json").write_text('{"ok":true}')
(tmp/"MISSING.json").write_text("{}")
added=snapper.compare(snap)
assert not added.ok and added.added==("MISSING.json",)

try:
    snapper.capture(["../secret.txt"])
    raise AssertionError("path escape accepted")
except ValueError as exc:
    assert str(exc)=="snapshot_path_escape"

(tmp/"MISSING.json").unlink()
snap2=snapper.capture(["POLICY.json","README.md","MISSING.json"],system_version="0.26.0")
assert snap2==snap

target=tmp/"state"/"PROJECT_STATE_SNAPSHOT.json"
snapper.write(snap,target)
assert json.loads(target.read_text())==snap
assert not target.with_suffix(".json.tmp").exists()

root=Path(__file__).resolve().parents[1]
system=json.loads((root/"ZOEOS_SYSTEM_MANIFEST.json").read_text())
core=json.loads((root/"CORE_ORCHESTRATION_MANIFEST.json").read_text())
voice_current=json.loads((root/"modules/ZoeVoiceGen/CURRENT.json").read_text())
voice_contract=validate_module_version_contract(
    system,voice_current,
    system_key="zoevoicegen",module_name="ZoeVoiceGen",minimum_compatible_version="1.2"
)
assert tuple(int(x) for x in system["version"].split(".")) >= (0,26,0)
assert system["core_orchestration"]["project_state_snapshot"] is True
assert core["project_state_snapshot"] is True
assert voice_contract["compatible"] is True
assert system["zoeforge"]["engine"]=="ZoeForge v1.1 / Hunyuan3D-2mv"
assert system["truthfulness"]["unfinished_media_engines_are_not_marked_complete"] is True

print(json.dumps({
  "v026_or_later_manifest_compatibility":"pass",
  "hash_only_snapshot":"pass",
  "deterministic_snapshot":"pass",
  "content_drift_detection":"pass",
  "missing_file_detection":"pass",
  "new_control_file_detection":"pass",
  "path_escape_rejected":"pass",
  "atomic_snapshot_write":"pass",
  "v025_runtime_contracts_preserved":"pass"
},indent=2))
