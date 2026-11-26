"""Explicit upstream metadata lookup and local CPU inference smoke check."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from .voxlock_candidate import FILES, MAX_MODEL_BYTES, MODEL, RATE, read_pcm, verify_models
from .voxlock_provision import REPO, REVISION, SUBFOLDER


def discover():
    """Network lookup only; returned LFS hashes are review inputs, not trust roots."""
    from huggingface_hub import HfApi
    expected = {f'{SUBFOLDER}/{name}': name for name in FILES}
    found = {}
    rows = HfApi().list_repo_tree(REPO, path_in_repo=SUBFOLDER, revision=REVISION,
                                 recursive=False, repo_type='model', token=False)
    for row in rows:
        if row.path not in expected:
            continue
        name = expected[row.path]
        lfs = getattr(row, 'lfs', None)
        digest = getattr(lfs, 'sha256', None)
        size = getattr(row, 'size', None)
        if (name in found or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                or type(size) is not int or not 0 < size <= MAX_MODEL_BYTES
                or getattr(lfs, 'size', None) != size):
            raise ValueError('invalid_upstream_file_metadata')
        found[name] = {'sha256': digest, 'bytes': size}
    if set(found) != set(FILES):
        raise ValueError('missing_upstream_file_metadata')
    return {'repo': REPO, 'revision': REVISION, 'files': found,
            'source': 'upstream_lfs_metadata', 'independently_verified': False,
            'production_ready': False}


def smoke(directory, hashes, mixture, enrollment):
    """Run the actual candidate CLI on authorised local WAVs, never auto-promote."""
    import numpy as np
    root = verify_models(directory, hashes)
    audio = read_pcm(mixture, 1, 30)
    sample = read_pcm(enrollment, 5, 30)
    if not np.any(audio) or not np.any(sample):
        raise ValueError('silent_input')
    # Snapshot the decoded inputs, so the report fingerprints exactly the data sent.
    import wave
    with tempfile.TemporaryDirectory(prefix='voxlock-preflight-') as temp:
        work = Path(temp)
        inputs = {}
        for name, values in [('mixture', audio), ('enrollment', sample)]:
            path = work/(name+'.wav')
            with wave.open(str(path), 'wb') as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
                w.writeframes((values*32768).astype('<i2').tobytes())
            inputs[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        request = work/'request.json'
        output = work/'output.wav'
        request.write_text(json.dumps({'schema_version':1,'operation':'voice_isolation','mode':'target',
            'source_audio':str(work/'mixture.wav'),'target_reference':str(work/'enrollment.wav'),
            'sample_rate':RATE,'cleanup':False,'keep_intermediates':False}), encoding='utf-8')
        command = [sys.executable,'-m','modules.ZoeVoiceGen.voxlock_candidate','--model-dir',str(root),
                   '--enroll-sha256',hashes[0],'--chunk-sha256',hashes[1],
                   '--request',str(request),'--output',str(output)]
        with tempfile.TemporaryFile() as log:
            start = time.perf_counter()
            subprocess.run(command,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.DEVNULL,timeout=45,check=True)
            elapsed = time.perf_counter()-start
            log.seek(0); raw = log.read(65537)
        if len(raw)>65536:
            raise ValueError('oversized_result')
        meta = json.loads(raw)
        if (not isinstance(meta,dict) or meta.get('ok') is not True or meta.get('operation') != 'voice_isolation'
                or meta.get('model') != MODEL or meta.get('model_sha256') != dict(zip(FILES,hashes))
                or meta.get('target_speaker_extraction') is not True or meta.get('research_only') is not True
                or meta.get('production_ready') is not False):
            raise ValueError('candidate_metadata_mismatch')
        if output.is_symlink() or not output.is_file():
            raise ValueError('missing_output')
        result = read_pcm(output,1,30)
        if result.shape != audio.shape:
            raise ValueError('output_alignment_mismatch')
        return {'state':'inference_smoke_completed','model':MODEL,'model_sha256':dict(zip(FILES,hashes)),
                'input_sha256':inputs,'output_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
                'output_silent':not bool(np.any(result)), 'elapsed_seconds':elapsed,
                'real_time_factor':elapsed/(len(audio)/RATE),'quality_measured':False,
                'offline_independently_verified':False,'production_ready':False,'runtime_readiness_changed':False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='mode',required=True)
    sub.add_parser('discover',help='explicit network metadata lookup')
    s = sub.add_parser('smoke',help='local candidate inference only')
    s.add_argument('directory');s.add_argument('mixture');s.add_argument('enrollment')
    s.add_argument('--enroll-sha256',required=True);s.add_argument('--chunk-sha256',required=True)
    a = p.parse_args(argv)
    try:
        report = discover() if a.mode=='discover' else smoke(a.directory,(a.enroll_sha256,a.chunk_sha256),a.mixture,a.enrollment)
        print(json.dumps(report,indent=2,allow_nan=False));return 0
    except Exception:
        print(json.dumps({'state':'preflight_blocked_or_failed','production_ready':False}),file=sys.stderr);return 2


if __name__=='__main__':
    raise SystemExit(main())
