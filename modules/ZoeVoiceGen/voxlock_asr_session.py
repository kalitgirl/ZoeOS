"""Research-only reusable CPU Whisper session, independent of speaker isolation."""
import argparse
import contextlib
import hashlib
import json
from pathlib import Path
import sys
import threading
import time


class Session:
    """Serial, bounded batch session; failures invalidate the decoder."""
    def __init__(self, identity, loader, reader, tokenizer, rss, *, clock=time.perf_counter):
        self.identity = identity
        self._reader, self._tokens, self._rss, self._clock = reader, tokenizer, rss, clock
        self._lock = threading.Lock()
        self._count = 0
        start = clock()
        self._decode = loader()
        self.load_seconds = clock() - start

    def close(self):
        with self._lock:
            self._decode = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def transcribe(self, audio):
        with self._lock:
            if self._decode is None:
                raise RuntimeError('session_closed')
            if self._count >= 64:
                raise RuntimeError('session_limit')
            pcm = self._reader(audio, 1, 30)
            start = self._clock()
            try:
                result = self._decode(pcm)
                if not isinstance(result, dict):
                    raise ValueError('invalid_output')
                words = self._tokens(result.get('text'))
                elapsed = self._clock() - start
                peak = self._rss()
            except Exception:
                self._decode = None
                raise
            self._count += 1
            duration = len(pcm) / 16000
            return {'index': self._count, 'recognized_words': len(words),
                    'audio_seconds': duration, 'decode_seconds': elapsed,
                    'decode_real_time_factor': elapsed / duration, 'peak_rss_bytes': peak}


def native_loader(checkpoint, digest, version):
    from .voxlock_whisper_worker import MAX_CHECKPOINT, DECODING, model_id
    model_id(digest, version)
    path = Path(checkpoint).expanduser()
    if path.is_symlink() or not path.is_file() or path.suffix != '.pt':
        raise ValueError('local_checkpoint_required')
    path = path.resolve(strict=True)
    if not 0 < path.stat().st_size <= MAX_CHECKPOINT:
        raise ValueError('checkpoint_size_invalid')
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
            raise ValueError('checkpoint_digest_mismatch')
    import whisper
    if whisper.__version__ != version:
        raise ValueError('whisper_version_mismatch')
    model = whisper.load_model(str(path), device='cpu')
    return lambda pcm: model.transcribe(pcm, **DECODING)


def onnx_loader(directory, manifest, digest):
    from .voxlock_onnx_whisper_worker import verify
    root, _ = verify(directory, manifest, digest)
    from zoeos_integration.zoespeech_onnx import OnnxWhisper
    model = OnnxWhisper(str(root))
    for part in (model.model.encoder, model.model.decoder):
        if part.session.get_providers() != ['CPUExecutionProvider']:
            raise ValueError('cpu_only_runtime_required')
    cfg = model.model.generation_config
    cfg.do_sample = False
    cfg.num_beams = 1
    cfg.num_return_sequences = 1
    return lambda pcm: model.transcribe(pcm, language='en')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='backend', required=True)
    for name, keys in [('native', ('checkpoint', 'checkpoint-sha256', 'whisper-version')),
                       ('onnx', ('directory', 'manifest', 'manifest-sha256'))]:
        b = sub.add_parser(name)
        b.add_argument('audio', nargs='+')
        for key in keys:
            b.add_argument('--' + key, required=True)
    a = p.parse_args(argv)
    try:
        if len(a.audio) > 64:
            raise ValueError('session_limit')
        from .voxlock_candidate import read_pcm
        from .voxlock_asr_benchmark import _tokens
        from .voxlock_asr_metrics import peak_rss_bytes
        with contextlib.redirect_stdout(sys.stderr):
            if a.backend == 'native':
                from .voxlock_whisper_worker import model_id
                identity = model_id(a.checkpoint_sha256, a.whisper_version)
                loader = lambda: native_loader(a.checkpoint, a.checkpoint_sha256, a.whisper_version)
            else:
                from .voxlock_onnx_whisper_worker import model_id
                identity = model_id(a.manifest_sha256)
                loader = lambda: onnx_loader(a.directory, a.manifest, a.manifest_sha256)
            with Session(identity, loader, read_pcm, _tokens, peak_rss_bytes) as session:
                rows = [session.transcribe(path) for path in a.audio]
                load = session.load_seconds
        print(json.dumps({'state': 'session_completed', 'model': identity, 'load_seconds': load,
                          'rows': rows, 'measurement_scope': 'serial_reused_model',
                          'production_ready': False, 'runtime_readiness_changed': False,
                          'quality_measured': False}, allow_nan=False))
        return 0
    except Exception:
        print(json.dumps({'state': 'session_blocked_or_failed', 'production_ready': False,
                          'runtime_readiness_changed': False}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
