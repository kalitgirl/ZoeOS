from __future__ import annotations

import difflib
import hashlib


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def unified_file_diff(path: str, operation: str, before: str, after: str) -> str:
    """Create the only patch-like material ZoeCode exposes; the host authors it."""
    from_name = "/dev/null" if operation == "create" else "a/" + path
    to_name = "b/" + path
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=from_name,
            tofile=to_name,
        )
    )
