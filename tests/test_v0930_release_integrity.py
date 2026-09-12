from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.93.0"
ARTIFACT = RELEASE / "ZoeOS_v0.93.0_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
VERIFIER = ROOT / "scripts" / "verify_stable_artifact.py"
MANIFEST = ROOT / "STABLE_ARTIFACT_SELF_CHECK_MANIFEST.json"
BASELINE = ROOT / "releases" / "v0.31.1" / "ZoeOS_v0.31.1_stable_step.json"
BASELINE_SHA = "b621dd6015a734efc961bc874b00be89c58b7da6875cc9bbc90d5b0ce01a5713"
EXPECTED_RELEASE_SHA = "c72d343646eb66fe564c4811f248dccdcb1ec38f259ed7c946e14498a909f9f2"

artifact_bytes = ARTIFACT.read_bytes()
actual_release_sha = hashlib.sha256(artifact_bytes).hexdigest()
checksum_sha, checksum_name = CHECKSUMS.read_text(encoding="utf-8").strip().split(maxsplit=1)
assert checksum_name == ARTIFACT.name
assert actual_release_sha == checksum_sha == EXPECTED_RELEASE_SHA

payload = json.loads(artifact_bytes)
manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
assert payload["version"] == "0.93.0"
assert payload["status"] == "validated_stable_step"
assert payload["stable_lineage_predecessor"] == "0.31.1"
assert payload["source_base"]["commit_sha"] == "eea5faafd32cf21dfb596aa716eadf6074a31f83"
assert payload["stable_baseline"]["artifact_sha256"] == BASELINE_SHA
assert hashlib.sha256(BASELINE.read_bytes()).hexdigest() == BASELINE_SHA
assert payload["proposal"]["fingerprint"] == "e36f29f1f478ea76de345fdc8d6e46ef030e14c3e33c5656a9d25d08f4abd109"
for key in ("executes_project_commands", "network_access", "git_mutation", "deployment_authority", "source_editing_authority"):
    assert manifest["properties"][key] is False

completed = subprocess.run(
    [sys.executable, str(VERIFIER), str(ARTIFACT), str(CHECKSUMS), "--json"],
    cwd=ROOT,
    text=True,
    capture_output=True,
    check=False,
)
assert completed.returncode == 0, completed.stderr
verified = json.loads(completed.stdout)
assert verified["verified"] is True
assert verified["actual_sha256"] == EXPECTED_RELEASE_SHA

print(json.dumps({
    "v0930_release_artifact_checksum": "pass",
    "v0930_verified_baseline_binding": "pass",
    "v0930_proposal_binding": "pass",
    "v0930_no_added_authority": "pass",
    "v0930_self_verification": "pass"
}, sort_keys=True))
