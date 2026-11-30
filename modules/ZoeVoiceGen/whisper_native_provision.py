"""Explicitly provision the official tiny.en checkpoint for offline research."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

DIGEST = 'd3dd57d32accea0b295c96e26691aa14d8822fac7d9d27d5dc00b4ca2826dd03'
URL = 'https://openaipublic.azureedge.net/main/whisper/models/' + DIGEST + '/tiny.en.pt'
MAX_BYTES = 100 * 1024**2


def _publish(source, destination, expected):
    """Publish only verified bytes; an existing destination is never replaced."""
    path = Path(destination)
    if path.name != 'tiny.en.pt':
        raise ValueError('tiny_en_filename_required')
    parent = path.parent.resolve(strict=True)
    path = parent / path.name
    if path.exists() or path.is_symlink():
        raise FileExistsError('destination_exists')
    digest = hashlib.sha256()
    size = 0
    with tempfile.TemporaryDirectory(prefix='.whisper-stage-', dir=parent) as temp:
        stage = Path(temp) / 'tiny.en.pt'
        with stage.open('xb') as out:
            while chunk := source.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError('checkpoint_too_large')
                digest.update(chunk)
                out.write(chunk)
            if not size or digest.hexdigest() != expected:
                raise ValueError('checkpoint_digest_mismatch')
            out.flush()
            os.fsync(out.fileno())
        os.link(stage, path)
    return {'state': 'checkpoint_verified', 'sha256': expected, 'bytes': size,
            'inference_executed': False, 'production_ready': False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination')
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--source')
    mode.add_argument('--download', action='store_true')
    a = p.parse_args(argv)
    try:
        if a.download:
            with urlopen(URL, timeout=30) as source:
                result = _publish(source, a.destination, DIGEST)
        else:
            path = Path(a.source)
            if path.is_symlink() or not path.is_file():
                raise ValueError('local_file_required')
            with path.open('rb') as source:
                result = _publish(source, a.destination, DIGEST)
        print(json.dumps(result))
        return 0
    except (OSError, ValueError):
        print(json.dumps({'state': 'provision_blocked_or_failed', 'inference_executed': False,
                          'production_ready': False}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
