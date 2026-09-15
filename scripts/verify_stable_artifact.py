#!/usr/bin/env python3
"""Read-only local SHA-256 verifier for ZoeOS stable artifacts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
_CHUNK_SIZE = 1024 * 1024


class VerificationError(ValueError):
    """Raised when verification inputs are missing, unsafe, or malformed."""


def _regular_file(path: Path, label: str) -> Path:
    if not path.exists():
        raise VerificationError(f"{label} not found: {path}")
    if path.is_symlink():
        raise VerificationError(f"{label} must not be a symlink: {path}")
    if not path.is_file():
        raise VerificationError(f"{label} is not a regular file: {path}")
    return path


def parse_checksum_file(checksum_path: Path, artifact_name: str) -> str:
    """Return a normalized digest from a strict one-line sha256sum file."""
    checksum_path = _regular_file(checksum_path, "checksum file")
    raw = checksum_path.read_text(encoding="utf-8")
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if len(lines) != 1:
        raise VerificationError("checksum file must contain exactly one non-empty line")

    parts = lines[0].split(maxsplit=1)
    if len(parts) != 2:
        raise VerificationError("checksum line must contain a digest and filename")

    digest, filename = parts
    if not _HEX64.fullmatch(digest):
        raise VerificationError("checksum digest must be exactly 64 hexadecimal characters")

    if filename.startswith("*"):
        filename = filename[1:]
    if "/" in filename or "\\" in filename:
        raise VerificationError("checksum filename must be a basename, not a path")
    if filename != artifact_name:
        raise VerificationError(
            f"checksum filename {filename!r} does not match artifact {artifact_name!r}"
        )
    return digest.lower()


def sha256_file(artifact_path: Path) -> str:
    artifact_path = _regular_file(artifact_path, "artifact")
    digest = hashlib.sha256()
    with artifact_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(artifact_path: Path, checksum_path: Path) -> dict[str, object]:
    """Verify an artifact without modifying either input."""
    artifact_path = _regular_file(artifact_path, "artifact")
    expected = parse_checksum_file(checksum_path, artifact_path.name)
    actual = sha256_file(artifact_path)
    return {
        "artifact": artifact_path.name,
        "expected_sha256": expected,
        "actual_sha256": actual,
        "verified": actual == expected,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify a local ZoeOS stable artifact against its published SHA-256."
    )
    parser.add_argument("artifact", type=Path, help="Path to the stable artifact")
    parser.add_argument("checksum", type=Path, help="Path to its one-line SHA256SUMS file")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit deterministic JSON instead of a compact text result",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = verify(args.artifact, args.checksum)
    except (OSError, UnicodeError, VerificationError) as exc:
        payload = {"verified": False, "error": str(exc)}
        if args.json:
            print(json.dumps(payload, sort_keys=True))
        else:
            print(f"ERROR {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, sort_keys=True))
    elif result["verified"]:
        print(f"PASS {result['artifact']} sha256={result['actual_sha256']}")
    else:
        print(
            f"FAIL {result['artifact']} expected={result['expected_sha256']} "
            f"actual={result['actual_sha256']}",
            file=sys.stderr,
        )
    return 0 if result["verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
