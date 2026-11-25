"""Local, pinned native Whisper worker for the paired ASR benchmark only."""
import argparse
import contextlib
import hashlib
import json
from pathlib import Path
import re
import sys
import time

from .voxlock_asr_metrics import peak_rss_bytes

from .voxlock_candidate import read_pcm

MAX_CHECKPOINT = 4 * 1024**3
DECODING = {'language': 'en', 'task': 'transcribe', 'fp16': False,
            'condition_on_previous_text': False, 'temperature': 0.0, 'verbose': None}


def model_id(digest, version):
    if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('trusted_checkpoint_sha256_required')
    if not isinstance(version, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,15}', version):
        raise ValueError('exact_whisper_version_required')
    return f'whisper-cpu-v1-{version}-{digest}'


def transcribe(checkpoint, digest, version, audio):
    """Trusted local checkpoint only: no downloads, prompts or live filters."""
    identity = model_id(digest, version)
    path = Path(checkpoint).expanduser()
    if path.is_symlink() or not path.is_file() or path.suffix != '.pt':
        raise ValueError('local_checkpoint_required')
    path = path.resolve(strict=True)
    if not 0 < path.stat().st_size <= MAX_CHECKPOINT:
        raise ValueError('checkpoint_size_invalid')
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
            raise ValueError('checkpoint_digest_mismatch')
    # Strict PCM input, including silence: do not suppress target-absent cases.
    pcm = read_pcm(audio, 1, 30)
    start = time.perf_counter()
    import whisper
    if getattr(whisper, '__version__', None) != version:
        raise ValueError('whisper_version_mismatch')
    # A filesystem path rather than a model name avoids upstream model downloads.
    model = whisper.load_model(str(path), device='cpu')
    loaded = time.perf_counter()
    result = model.transcribe(pcm, **DECODING)
    decoded = time.perf_counter()
    if not isinstance(result, dict) or not isinstance(result.get('text'), str) or len(result['text']) > 16000:
        raise ValueError('invalid_whisper_output')
    return {'ok': True, 'model': identity, 'text': result['text'].strip(),
            'checkpoint_sha256': digest, 'whisper_version': version,
            'decoding_profile': 'native_cpu_v1', 'research_only': True,
            'performance': {'model_load_seconds': loaded-start, 'decode_seconds': decoded-loaded,
                            'peak_rss_bytes': peak_rss_bytes()}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--checkpoint-sha256', required=True)
    parser.add_argument('--whisper-version', required=True)
    parser.add_argument('audio')
    args = parser.parse_args(argv)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = transcribe(args.checkpoint, args.checkpoint_sha256, args.whisper_version, args.audio)
        print(json.dumps(result, allow_nan=False))
        return 0
    except Exception:
        print(json.dumps({'ok': False, 'error': 'local_whisper_worker_failed'}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
