import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.project_state_snapshot import ProjectStateSnapshot
from zoeos_integration.snapshot_change_guard import SnapshotBoundChangeGuard

tmp=Path(tempfile.mkdtemp())
(tmp/"zoeos_integration").mkdir()
(tmp/"tests").mkdir()
(tmp/"docs").mkdir()
(tmp/"zoeos_integration"/"a.py").write_text("a=1")
(tmp/"tests"/"test_a.py").write_text("pass")
(tmp/"docs"/"note.md").write_text("n")

paths=["zoeos_integration/a.py","tests/test_a.py","docs/note.md","zoeos_integration/new.py"]
snapper=ProjectStateSnapshot(tmp)
snapshot=snapper.capture(paths,system_version="0.27.0")
policy={
  "max_files":3,
  "allowed_prefixes":["zoeos_integration/","tests/"],
  "protected_paths":["zoeos_integration/protected.py"],
  "required_tests":["smoke","compile"]
}
guard=SnapshotBoundChangeGuard(tmp,policy)

good={
  "snapshot_fingerprint":snapshot["fingerprint"],
  "touched_files":["zoeos_integration/a.py","zoeos_integration/new.py"],
  "required_tests":["smoke","compile"]
}
decision=guard.validate(good,snapshot)
assert decision.accepted, decision.reasons

bad_fp=dict(good); bad_fp["snapshot_fingerprint"]="0"*64
d=guard.validate(bad_fp,snapshot)
assert not d.accepted and "snapshot_fingerprint_mismatch" in d.reasons

(tmp/"zoeos_integration"/"a.py").write_text("a=2")
d=guard.validate(good,snapshot)
assert not d.accepted and "project_state_drift" in d.reasons
assert "snapshot_changed:zoeos_integration/a.py" in d.reasons
(tmp/"zoeos_integration"/"a.py").write_text("a=1")

for plan,reason in [
  ({**good,"touched_files":["docs/note.md"]},"target_outside_allowed_scope:docs/note.md"),
  ({**good,"touched_files":["tests/unknown.py"]},"target_not_in_snapshot:tests/unknown.py"),
  ({**good,"touched_files":["zoeos_integration/protected.py"]},"protected_path:zoeos_integration/protected.py"),
  ({**good,"commands":["rm -rf ."]},"commands_forbidden"),
  ({**good,"required_tests":["smoke"]},"required_test_missing:compile"),
  ({**good,"touched_files":["zoeos_integration/a.py","tests/test_a.py","zoeos_integration/new.py","tests/extra.py"]},"excessive_scope"),
]:
    d=guard.validate(plan,snapshot)
    assert not d.accepted and reason in d.reasons,(reason,d.reasons)

escape={**good,"touched_files":["../outside.py"]}
d=guard.validate(escape,snapshot)
assert not d.accepted and "change_plan_path_escape" in d.reasons

print(json.dumps({
 "snapshot_bound_plan_accepts":"pass",
 "snapshot_fingerprint_mismatch_rejected":"pass",
 "state_drift_rejected":"pass",
 "out_of_scope_target_rejected":"pass",
 "target_not_in_snapshot_rejected":"pass",
 "protected_path_rejected":"pass",
 "commands_rejected":"pass",
 "required_tests_enforced":"pass",
 "excessive_scope_rejected":"pass",
 "path_escape_rejected":"pass"
},indent=2))
