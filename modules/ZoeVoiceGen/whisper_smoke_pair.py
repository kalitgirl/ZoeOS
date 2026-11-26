"""Run RC58 on the two pinned RC69 WAVs; never install or download models."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

CASES = {
    'speech.wav': ('607c36ffa7d143cabeb6fda8aec8b37b2a7eaada0069da5d0a7ec84751f6b02b', 59929, False),
    'silence.wav': ('20eaebffe1816e0ffa6f7f854f5ef4ea80d5349faaf0ce1fec1b713e7fde58fa', 32000, True),
}


def verified_inputs(root):
    result = {}
    for name, (digest, frames, silent) in CASES.items():
        with (Path(root) / name).open('rb') as f:
            raw = f.read(200001)
        if len(raw) > 200000 or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('fixture_digest_mismatch:' + name)
        with wave.open(io.BytesIO(raw), 'rb') as wav:
            pcm = wav.readframes(frames)
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()) != (1, 2, 16000, frames):
                raise ValueError('fixture_format_mismatch:' + name)
            if len(pcm) != frames * 2 or (not any(pcm)) != silent:
                raise ValueError('fixture_pcm_mismatch:' + name)
        result[name] = raw
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('fixtures')
    sub = p.add_subparsers(dest='backend', required=True)
    sub.add_parser('verify')
    for backend, keys in [('native', ('checkpoint', 'checkpoint-sha256', 'whisper-version')),
                          ('onnx', ('directory', 'manifest', 'manifest-sha256'))]:
        b = sub.add_parser(backend)
        for key in keys:
            b.add_argument('--' + key, required=True)
    a = p.parse_args(argv)
    report = {'backend': a.backend, 'fixture_verified': False, 'cases': {},
              'quality_measured': False, 'production_ready': False}
    try:
        inputs = verified_inputs(a.fixtures)
        report['fixture_verified'] = True
    except (OSError, ValueError, wave.Error, EOFError):
        report['state'] = 'fixture_rejected'
        print(json.dumps(report, indent=2))
        return 3
    if a.backend == 'verify':
        report['state'] = 'fixtures_verified_no_inference'
        print(json.dumps(report, indent=2))
        return 0
    if a.backend == 'native':
        options = ['--checkpoint', a.checkpoint, '--checkpoint-sha256', a.checkpoint_sha256,
                   '--whisper-version', a.whisper_version]
        identity = 'whisper-cpu-v1-' + a.whisper_version + '-' + a.checkpoint_sha256
    else:
        options = ['--directory', a.directory, '--manifest', a.manifest,
                   '--manifest-sha256', a.manifest_sha256]
        identity = 'whisper-onnx-cpu-v1-' + a.manifest_sha256
    with tempfile.TemporaryDirectory(prefix='zoe-smoke-pair-') as temp:
        for name, raw in inputs.items():
            path = Path(temp) / name
            path.write_bytes(raw)
            command = [sys.executable, '-m', 'modules.ZoeVoiceGen.voxlock_asr_smoke', a.backend, str(path), *options]
            try:
                run = subprocess.run(command, capture_output=True, text=True, timeout=65)
                row = json.loads(run.stdout)
                digest, frames, silent = CASES[name]
                if (run.returncode != 0 or row.get('state') != 'asr_smoke_completed'
                        or row.get('model') != identity or row.get('audio_sha256') != digest
                        or row.get('audio_seconds') != frames / 16000 or row.get('input_silent') is not silent
                        or row.get('production_ready') is not False):
                    raise ValueError('invalid_smoke_result')
                report['cases'][name] = {'state': 'completed', 'report': row}
            except (OSError, ValueError, TypeError, AttributeError, subprocess.TimeoutExpired):
                report['cases'][name] = {'state': 'blocked_or_failed'}
    complete = all(row['state'] == 'completed' for row in report['cases'].values())
    report['state'] = 'both_smokes_completed' if complete else 'smoke_pair_incomplete'
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if complete else 2


if __name__ == '__main__':
    raise SystemExit(main())
