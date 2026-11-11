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
SOURCE = ROOT / "character/source_art/zoe-v510"

def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()

def reconstruct(directory: Path = SOURCE, output: Path | None = None) -> list[Path]:
    directory = directory.resolve()
    manifest = json.loads((directory / "archive-manifest.json").read_text(encoding="utf-8"))
    if manifest["schema"] != "zoeos.v510-source-archive.v1":
        raise ValueError("Unknown source archive manifest")
    target = output or (directory / "restored")
    prepared = []
    names = set()
    # Validate all objects before creating any output.
    for item in manifest["archives"]:
        name = item["name"]
        if Path(name).name != name or "\\" in name or not name.endswith(".zip") or name in names:
            raise ValueError("Untrusted archive name")
        names.add(name)
        if not item["parts"]:
            raise ValueError("Missing archive parts")
        sections = []
        for chunk in item["parts"]:
            part = chunk["path"]
            prefix = "character/source_art/zoe-v510/archives/"
            filename = part.removeprefix(prefix)
            if not part.startswith(prefix) or Path(filename).name != filename or "\\" in filename or not filename.startswith(name + ".part"):
                raise ValueError("Untrusted archive part")
            path = (directory / "archives" / filename).resolve()
            if not path.is_relative_to(directory):
                raise ValueError("Untrusted archive part")
            data = path.read_bytes()
            if len(data) != chunk["size_bytes"] or sha256(data) != chunk["sha256"]:
                raise ValueError("Source artwork part failed integrity: " + part)
            sections.append(data)
        result = b"".join(sections)
        if len(result) != item["size_bytes"] or sha256(result) != item["sha256"]:
            raise ValueError("Original authoring source archive failed integrity: " + name)
        prepared.append((name, result))
    if target.exists() and any((target / name).exists() for name,_ in prepared):
        raise FileExistsError("Refusing to overwrite restored Zoe artwork")
    target.mkdir(parents=True, exist_ok=True)
    for name, result in prepared:
        with (target / name).open("xb") as restored:
            restored.write(result)
    return [target / name for name,_ in prepared]

if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--output-dir",type=Path)
    options = arg.parse_args()
    print("\n".join(map(str,reconstruct(output=options.output_dir))))
