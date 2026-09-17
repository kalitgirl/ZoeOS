"""Check the repair package, preserved p6 provenance, and required CI guards."""
import ast
import hashlib
import json
from pathlib import Path
from release_baseline import historical_digest

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases/v0.94.0-p7"
NAME = "ZoeOS_v0.94.0-p7_stable_step.json"

def digest(path):
    assert path.is_file() and not path.is_symlink(), str(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()

assert (RELEASE / NAME).is_file(), "versioned repair artifact is missing"
payload = json.loads((RELEASE / NAME).read_text(encoding="utf-8"))
assert payload["version"] == "0.94.0-p7"
assert payload["repository"] == "kalitgirl/ZoeOS"
assert (RELEASE / "SHA256SUMS.txt").read_text() == f"{digest(RELEASE / NAME)}  {NAME}\n"
base = payload["stable_base"]
assert base["version"] == "0.94.0-p6"
assert base["artifact_sha256"] == "d7e92f6b8614dd252749686236f166fc1264148e3aa4302909f6737a5cfc0b65"
assert digest(ROOT / base["artifact"]) == base["artifact_sha256"]
previous = json.loads((ROOT / base["artifact"]).read_text())
for relative, expected in previous["implementation_files_sha256"].items():
    assert digest(ROOT / relative) == expected, relative
for relative, expected in payload["implementation_files_sha256"].items():
    assert not Path(relative).is_absolute() and ".." not in Path(relative).parts
    assert historical_digest(ROOT, 'v0.94.0-p7', relative) == expected, relative
assert payload["authority_added"] is False
assert payload["validation"]["remote_ci"] == "required_on_exact_packaged_candidate_before_promotion"
assert payload["learning_rules"] and payload["required_validation"]
workflow = (ROOT / ".github/workflows/zoeos-v081-avatar.yml").read_text()
assert "compileall -q zoeos_integration zoeos_ui skills tests run_zoeos.py" in workflow
assert "test_chatgpt_enhanced.py" in workflow
assert "tests/smoke_test_v*.py" in workflow
assert "avatar_rig_loading.test.cjs" in workflow
# An uploaded escaped text blob must never silently remove a test from discovery.
module = ast.parse((ROOT / "tests/test_chatgpt_enhanced.py").read_text())
tests = [node for node in ast.walk(module) if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
assert len(tests) >= 14
print(json.dumps({
    "v0940p7_checksum": "pass",
    "v0940p7_p6_history_unchanged": "pass",
    "v0940p7_repair_file_binding": "pass",
    "v0940p7_ci_guards_present": "pass",
    "v0940p7_no_added_authority": "pass",
}, sort_keys=True))
