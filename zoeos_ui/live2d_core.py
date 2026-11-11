"""Read the separately installed, qualified Cubism Core without bundling it."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path


CORE_VERSION = "6.0.1"
CORE_SHA256 = "8741f739779b5d5210872bd3d7d99f0f1e56e6c87409e7d26d6bb4b80aa1ef47"
CORE_BYTES = 228042
CORE_URL = "/runtime/live2d/live2dcubismcore.min.js"


class LocalCubismCore:
    """Only serve the exact official runtime used to qualify this draft."""

    def __init__(self, project_root: Path):
        self.project_root = Path(project_root)

    def read(self) -> tuple[bytes | None, str | None]:
        configured = os.environ.get("ZOEOS_CUBISM_CORE_FILE", "").strip()
        path = (Path(configured).expanduser() if configured else
                self.project_root / ".zoeos_runtime/live2d/live2dcubismcore.min.js")
        try:
            # Bound the read before inspecting untrusted local installation bytes.
            with path.open("rb") as stream:
                raw = stream.read(CORE_BYTES + 1)
        except (OSError, ValueError):
            return None, "cubism_core_not_installed"
        if len(raw) != CORE_BYTES or hashlib.sha256(raw).hexdigest() != CORE_SHA256:
            return None, "cubism_core_integrity_mismatch"
        return raw, None

    def status(self) -> dict:
        raw, error = self.read()
        report = {
            "available": raw is not None,
            "core_version": CORE_VERSION,
            "url": CORE_URL,
            "sha256": CORE_SHA256,
            "bundled": False,
        }
        if error:
            report["error"] = error
        return report
