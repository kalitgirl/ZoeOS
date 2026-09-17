"""Verify immutable release evidence after deliberately superseding source files.

Only explicitly archived files use frozen bytes. Unchanged paths still bind to
the working tree; current behavior is tested separately in regression suites.
"""
from pathlib import Path
import hashlib


def historical_digest(root: Path, version: str, relative: str) -> str:
    path = Path(relative)
    assert not path.is_absolute() and '..' not in path.parts
    archived = root / 'releases/source-baselines' / version / (relative + '.txt')
    source = archived if archived.is_file() else root / relative
    assert source.is_file() and not source.is_symlink(), str(source)
    return hashlib.sha256(source.read_bytes()).hexdigest()
