"""Exercise the declared standalone command and its published component inputs."""
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoeos_integration.stable_publication_contract import verify_publication_contract
from zoeos_integration import anchor_bound_planner

manifest = json.loads((ROOT / "zoeos_integration/ANCHOR_BOUND_PLANNER_MANIFEST.json").read_text())
assert manifest["release_status"] == "unpublished_component"
for key in ("entrypoint", "policy", "instructions", "learning_rules", "focused_test", "publication_contract"):
    assert (ROOT / manifest[key]).is_file(), key
policy = json.loads((ROOT / manifest["policy"]).read_text())
assert policy["limits"]["maximum_required_gates"] == 32
assert policy["limits"]["maximum_project_files"] == anchor_bound_planner._MAX_PROJECT_FILES == 10_000
assert policy["limits"]["maximum_project_bytes"] == anchor_bound_planner._MAX_PROJECT_BYTES == 100_000_000
assert all(value is False for value in policy["authority"].values())
rules = json.loads((ROOT / manifest["learning_rules"]).read_text())
assert rules["persistence_authority"] is False
evidence = verify_publication_contract(ROOT, manifest["publication_contract"])
assert evidence["status"] == "verified"
assert evidence["maintenance_chain"][-1]["version"] == manifest["stable_base"]["version"]
assert evidence["maintenance_chain"][-1]["artifact_sha256"] == manifest["stable_base"]["sha256"]

environment = os.environ.copy()
environment.pop("PYTHONPATH", None)
result = subprocess.run(
    [sys.executable, manifest["focused_test"]], cwd=ROOT, env=environment,
    capture_output=True, text=True, timeout=60,
)
assert result.returncode == 0, result.stdout + result.stderr
print("Anchor-bound planner: verified p8 inputs, advisory policy and standalone focused command passed")
