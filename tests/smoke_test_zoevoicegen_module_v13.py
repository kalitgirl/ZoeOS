from __future__ import annotations

import json
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from skills.voicegen.module_runner import ZoeVoiceGenRunner
from zoeos_integration.module_integrity import inspect_active_module_release

MODULE = ROOT / "modules" / "ZoeVoiceGen"
CURRENT = json.loads((MODULE / "CURRENT.json").read_text(encoding="utf-8"))
integrity = inspect_active_module_release(MODULE, CURRENT)

assert integrity["part_count"] > 0
assert len(integrity["fingerprint_sha256"]) == 64

with tempfile.TemporaryDirectory() as tmp:
    runner = ZoeVoiceGenRunner(Path(tmp) / "voicegen")
    health = runner.health()
    if integrity["runtime_ready"]:
        assert health["backend"] == "command"
        assert health["bundled_module_version"] == CURRENT["version"]
        backend = Path(health["bundled_backend"])
        assert backend.exists()
        assert "modules" in backend.parts
    else:
        assert integrity["blockers"]
        assert health["backend"] == "none"
        assert health["ok"] is False
        assert health["bundled_module_error"] == integrity["blockers"][0]

print(json.dumps({
    "zoevoicegen_active_module_integrity_checked": "pass",
    "version_pointer": CURRENT["version"],
    "runtime_ready": integrity["runtime_ready"],
    "blockers": integrity["blockers"],
    "integrity_fingerprint": integrity["fingerprint_sha256"],
}))
