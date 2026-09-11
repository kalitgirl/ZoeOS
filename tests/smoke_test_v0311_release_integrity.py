from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "releases" / "v0.31.1"
ARTIFACT = RELEASE / "ZoeOS_v0.31.1_stable_step.json"
CHECKSUMS = RELEASE / "SHA256SUMS.txt"
PREDECESSOR_SUMS = ROOT / "releases" / "v0.31.0" / "SHA256SUMS.txt"
MANIFEST = ROOT / "DEVELOPMENT_SESSION_MANIFEST.json"

artifact_bytes = ARTIFACT.read_bytes()
actual_sha = hashlib.sha256(artifact_bytes).hexdigest()
checksum_line = CHECKSUMS.read_text(encoding="utf-8").strip()
expected_sha, filename = checksum_line.split(maxsplit=1)
assert filename == ARTIFACT.name
assert actual_sha == expected_sha == "b621dd6015a734efc961bc874b00be89c58b7da6875cc9bbc90d5b0ce01a5713"

payload = json.loads(artifact_bytes)
manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
assert payload["schema"] == "zoeos.stable-step.v1"
assert payload["version"] == "0.31.1"
assert payload["status"] == "validated_stable_step"
assert payload["stable_lineage_predecessor"] == "0.31.0"
assert payload["stable_baseline"]["artifact_sha256"] == "4eda5234102bf636f5f5f922893afda7b5de02a24971da8ec2f742f79adfcb6e"
assert "4eda5234102bf636f5f5f922893afda7b5de02a24971da8ec2f742f79adfcb6e  ZoeOS_v0.31.0_stable_step.json" in PREDECESSOR_SUMS.read_text(encoding="utf-8")
assert payload["implementation"]["component"] == manifest["component"] == "DevelopmentSessionStore"
assert payload["implementation"]["candidate_id"] == manifest["candidate_id"] == "persist_verified_development_sessions"
assert payload["implementation"]["implementation_head_sha"] == "659971c7a23239cecfc2f0ac1914e2065b005a4e"
assert payload["validation"]["focused_smoke"]["result"] == "pass"
assert payload["validation"]["focused_smoke"]["cases"] == 34
assert all(run["result"] == "success" for run in payload["validation"]["github_actions"])
assert payload["self_development"]["execution_authority_added"] is False
for key in ("executes_commands", "edits_project_source", "stages_or_pushes", "merges", "promotes"):
    assert manifest["properties"][key] is False

print(json.dumps({
    "v0311_release_artifact_checksum": "pass",
    "v0311_stable_lineage_pointer": "pass",
    "v0311_validated_implementation_head": "pass",
    "v0311_development_session_manifest_binding": "pass",
    "v0311_no_execution_authority": "pass"
}, sort_keys=True))
