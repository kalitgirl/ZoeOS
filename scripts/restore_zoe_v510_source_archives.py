#!/usr/bin/env python3
"""Reconstruct the original Zoe v5.10 artwork archives from committed Git blobs.

No network, no extraction, no overwrites. Validates every part and whole ZIP.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = ROOT / "character/source_art/zoe-v510/archives"

def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()

def reconstruct(directory: Path = ARCHIVES, output: Path | None = None) -> list[Path]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["schema"] != "zoeos.source-art.v510":
        raise ValueError("Unknown source archive manifest")
    target = output or (directory / "restored")
    prepared = []
    # Validate all objects before creating any output.
    for item in manifest["archives"]:
        name = item["name"]
        if Path(name).name != name or not name.endswith(".zip"):
            raise ValueError("Untrusted archive name")
        if item["parts"]:
            sections = []
            for chunk in item["parts"]:
                part = chunk["filename"]
                if Path(part).name != part or not part.startswith(name + ".part"):
                    raise ValueError("Untrusted archive part")
                data = (directory / part).read_bytes()
                if len(data) != chunk["bytes"] or sha256(data) != chunk["sha256"]:
                    raise ValueError("Source artwork part failed integrity: " + part)
                sections.append(data)
            result = b"".join(sections)
        else:
            result = (directory / name).read_bytes()
        if len(result) != item["bytes"] or sha256(result) != item["sha256"]:
            raise ValueError("Original authoring source archive failed integrity: " + name)
        prepared.append((name, result))
    if target.exists() and any((target / name).exists() for name,_ in prepared):
        raise FileExistsError("Refusing to overwrite restored Zoe artwork")
    target.mkdir(parents=True, exist_ok=True)
    for name, result in prepared:
        (target / name).write_bytes(result)
    return [target / name for name,_ in prepared]

if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--output-dir",type=Path)
    options = arg.parse_args()
    print("\n".join(map(str,reconstruct(output=options.output_dir))))
