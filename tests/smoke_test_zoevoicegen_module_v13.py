from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from skills.voicegen.module_runner import ZoeVoiceGenRunner

MODULE = ROOT / "modules" / "ZoeVoiceGen"
CURRENT = json.loads((MODULE / "CURRENT.json").read_text(encoding="utf-8"))

assert CURRENT["version"] == "1.3"
release = MODULE / CURRENT["release_path"]
parts = sorted(release.glob(CURRENT["archive_parts_glob"]))
assert parts, "ZoeVoiceGen release parts missing"

archive = base64.b64decode("".join(p.read_text(encoding="ascii").strip() for p in parts), validate=True)
assert hashlib.sha256(archive).hexdigest() == CURRENT["archive_sha256"]

with tempfile.TemporaryDirectory() as tmp:
    runner = ZoeVoiceGenRunner(Path(tmp) / "voicegen")
    health = runner.health()
    assert health["backend"] == "command"
    assert health["bundled_module_version"] == "1.3"
    assert health["version"] in {"1.3", "1.3.0"}
    assert health["operations"]["voice_isolation"]["ready"] is True
    backend = Path(health["bundled_backend"])
    assert backend.exists()
    assert "modules" in backend.parts

print(json.dumps({
    "zoevoicegen_module_v13": "pass",
    "version_pointer": CURRENT["version"],
    "archive_sha256": CURRENT["archive_sha256"],
    "versioned_runtime_extraction": "pass",
}))
