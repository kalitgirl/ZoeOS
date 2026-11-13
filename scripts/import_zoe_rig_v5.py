#!/usr/bin/env python3
"""Stage the pinned Zoe Rig v5.00.00 walking preview without activating it.

This is an experimental standalone HTML rig, not a Cubism model3/moc3 import.
Run from anywhere with: python scripts/import_zoe_rig_v5.py /path/to/Zoe_Rig_v5.00.00_Walking_Review_Checkpoint.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, BadZipFile

EXPECTED_SHA256 = "92e7895d87ef4fc0952f3c709e663df7d7ef502393e0489150315a609c31ccf5"
VERSION = "5.00.00"
PREFIX = "Zoe_Rig_v5.00.00_Walking_Review_Checkpoint/"
HTML_FILE = PREFIX + "Zoe_Pose_Timeline_Rig_Preview.html"
README_FILE = PREFIX + "README.md"
SOURCE_FILE = PREFIX + "source_v3.70.00.zip"
REQUIRED = {HTML_FILE, README_FILE, SOURCE_FILE}
ORIGINAL_PREVIEW_SHA256 = "c9cc9dfd63651efad159e3f6faf2aaf6c1f8c490aafbacb5e53eeb33140a1276"
# v5.00.00 has one unbound identifier in adaptiveJointFactor; the current pose
# is stored in the existing global 'vals' object. Keep the fix narrowly scoped.
PATCH_FROM = b"Number(angles[key]||0)"
PATCH_TO = b"Number(vals[key]||0)"
PRE_BRIDGE_SHA256 = "9cb213475f320f8958f6843389ad892a7ff6d62e21cbb89c961bb7ac1dc808e7"
# The sandboxed iframe accepts ONLY parent-originating numeric pose commands.
# No eval, network, child-to-parent commands or main-renderer modification.
BRIDGE_SCRIPT = r"""<script>
(() => {
  'use strict';
  const keys = ['sl','el','sr','er','hl','kl','hr','kr'];
  window.addEventListener('message', event => {
    if (event.source !== window.parent) return;
    const message = event.data;
    if (!message || message.type !== 'zoe-v5-review-pose' || message.version !== 1
        || !message.pose || typeof message.pose !== 'object'
        || Array.isArray(message.pose)) return;
    // Reject unsupported channels before touching the native walk timeline.
    if (Object.keys(message.pose).length !== keys.length) return;
    for (const key of keys) {
      if (!Object.prototype.hasOwnProperty.call(message.pose, key)) return;
      const angle = message.pose[key];
      if (typeof angle !== 'number' || !Number.isFinite(angle) || Math.abs(angle) > 65) return;
    }
    // Only a fully validated pose may interrupt native playback.
    if (typeof walkInitial !== 'undefined' && walkInitial) stopAlternatingWalk();
    for (const key of keys) {
      vals[key] = limitAngle(key, message.pose[key]);
      const slider = document.getElementById(key);
      if (slider) slider.value = String(vals[key]);
      const value = document.getElementById('o_' + key);
      if (value) value.textContent = vals[key] + '°';
      const joint = document.getElementById('joint_' + key + '_val');
      if (joint) joint.textContent = vals[key] + '°';
    }
    draw();
  });
})();
</script>""".encode("utf-8")
REVIEW_UNFIXED_LAYOUT_SHA256 = "edbdc701b26f6fe735b799ded106f78176b5966e1bc15ba771ff23a9266e144b"
REVIEW_FIXED_LAYOUT_SHA256 = "8d662968eb79fffb967999ddb43db7eebfe9391e3d86003baa6e90be31b489a4"
FLEX_FROM = b"main{display:flex;gap:16px;padding:16px;flex-wrap:wrap}"
FLEX_TO = b"main{display:flex;gap:16px;padding:16px;flex-wrap:wrap;align-items:flex-start}"

def prevent_review_canvas_stretch(html: bytes) -> bytes:
    if digest(html) != REVIEW_UNFIXED_LAYOUT_SHA256 or html.count(FLEX_FROM) != 1:
        raise ValueError("Unexpected v5 review canvas source; layout change refused")
    corrected = html.replace(FLEX_FROM, FLEX_TO)
    if digest(corrected) != REVIEW_FIXED_LAYOUT_SHA256:
        raise ValueError("Unexpected v5 reviewed layout digest")
    return corrected

TARGET = Path(__file__).resolve().parents[1] / "zoeos_ui/assets/experimental/zoe-rig-v5"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def repair_preview(html: bytes, expected_sha256: str = ORIGINAL_PREVIEW_SHA256) -> bytes:
    if digest(html) != expected_sha256:
        raise ValueError("Unknown original preview bytes; refusing runtime patch")
    if html.count(PATCH_FROM) != 1:
        raise ValueError("Expected v5 adaptiveJointFactor bug not found exactly once")
    return html.replace(PATCH_FROM, PATCH_TO)


def attach_review_bridge(html: bytes) -> bytes:
    if digest(html) != PRE_BRIDGE_SHA256:
        raise ValueError("Repaired preview changed; controller bridge refused")
    marker = b"</body>"
    if html.count(marker) != 1 or b'zoe-v5-review-pose' in html:
        raise ValueError("Unexpected preview script location")
    return html.replace(marker, BRIDGE_SCRIPT + marker)


def unpack(archive: Path, target: Path = TARGET) -> dict:
    archive = Path(archive)
    content = archive.read_bytes()
    if digest(content) != EXPECTED_SHA256:
        raise ValueError("Unrecognised Zoe Rig v5.00.00 archive digest; import refused")
    try:
        with ZipFile(archive) as bundle:
            if set(bundle.namelist()) != REQUIRED:
                raise ValueError("Unexpected or missing v5 archive members")
            if any(i.is_dir() or i.file_size > 3_000_000 for i in bundle.infolist()):
                raise ValueError("Unexpected v5 payload size or directory")
            html = bundle.read(HTML_FILE)
            readme = bundle.read(README_FILE)
            source = bundle.read(SOURCE_FILE)
        with ZipFile(__import__('io').BytesIO(source)) as nested:
            if not any(p.endswith('Zoe_Pose_Timeline_Rig_Preview.html') for p in nested.namelist()):
                raise ValueError("Embedded predecessor is missing its preview")
    except BadZipFile as exc:
        raise ValueError("Invalid or damaged rig archive") from exc
    if b'Zoe Rig v5.00.00' not in html or b'runV5Smoke' not in html:
        raise ValueError("Rig version label or smoke test missing")
    html = prevent_review_canvas_stretch(attach_review_bridge(repair_preview(html)))
    target.mkdir(parents=True, exist_ok=True)
    filenames = {"preview.html": html, "README-source.md": readme, "source_v3.70.00.zip": source}
    for name, data in filenames.items():
        (target / name).write_bytes(data)
    manifest = {
        "version": VERSION,
        "kind": "experimental_standalone_html_preview",
        "active_avatar": False,
        "cubism_runtime_model": False,
        "validation": "source_digest_checked; identifier_repaired; opt_in_review_bridge_injected",
        "patch": {"identifier": "adaptiveJointFactor", "original_sha256": ORIGINAL_PREVIEW_SHA256,
                  "from": PATCH_FROM.decode(), "to": PATCH_TO.decode(),
                  "patched_preview_sha256": PRE_BRIDGE_SHA256,
                  "review_bridge_preview_sha256": digest(html)},
        "source_archive_sha256": EXPECTED_SHA256,
        "preview_layout": "preserve_700x1000_ratio_no_flex_column_stretch",
        "files": {name: {"sha256": digest(data), "bytes": len(data)} for name, data in filenames.items()},
        "constraints": [
            "Does not alter canonical character identity or active renderer",
            "Do not label as production-ready without visual and gait inspection",
            "Not compatible with Cubism importer without separately authored model3/moc3",
        ],
    }
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    result = unpack(args.archive)
    print(json.dumps({"installed": str(TARGET), "version": result["version"],
                      "active_avatar": result["active_avatar"]}, indent=2))


if __name__ == "__main__":
    main()
