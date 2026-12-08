"""Research-only local VoxLock 1.3.1 / ONNX v2 candidate for RC45."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import wave

RATE = 16000
MODEL = 'voxlock-v2-int8'
VERSION = '1.3.1'
FILES = ('enroll.onnx', 'chunk_int8.onnx')
MAX_MODEL_BYTES = 256 * 1024 * 1024


def verify_models(directory, hashes):
    root = Path(directory).resolve(strict=True)
    if not root.is_dir() or len(hashes) != 2:
        raise ValueError('invalid_model_directory')
    for name, expected in zip(FILES, hashes):
        if not isinstance(expected,str) or not re.fullmatch(r'[0-9a-f]{64}',expected):
            raise ValueError('explicit_sha256_required')
        path = root/name
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_MODEL_BYTES:
            raise ValueError('missing_or_invalid_model')
        with path.open('rb') as f:
            actual = hashlib.file_digest(f,'sha256').hexdigest()
        if actual != expected:
            raise ValueError('model_digest_mismatch')
    return root


def read_pcm(path, minimum, maximum):
    import numpy as np
    with Path(path).open('rb') as f:
        raw = f.read(maximum*RATE*2+65537)
    if len(raw)>maximum*RATE*2+65536:
        raise ValueError('wav_too_large')
    with wave.open(io.BytesIO(raw),'rb') as w:
        n = w.getnframes()
        if (w.getnchannels(),w.getsampwidth(),w.getframerate()) != (1,2,RATE) or not minimum*RATE <= n <= maximum*RATE:
            raise ValueError('invalid_pcm_format')
        pcm = w.readframes(n)
    if len(pcm)!=n*2:
        raise ValueError('truncated_pcm')
    return np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768


def run(request, output, directory, hashes):
    import numpy as np
    root = verify_models(directory,hashes)
    with Path(request).open('rb') as f:
        raw=f.read(65537)
    if len(raw)>65536:
        raise ValueError('request_too_large')
    req=json.loads(raw)
    if (not isinstance(req,dict) or set(req)!={'schema_version','operation','mode','source_audio','target_reference','sample_rate','cleanup','keep_intermediates'}
            or type(req['schema_version']) is not int or req['schema_version']!=1 or req['operation']!='voice_isolation'
            or req['mode']!='target' or req['sample_rate']!=RATE or req['cleanup'] is not False or req['keep_intermediates'] is not False):
        raise ValueError('invalid_target_request')
    audio=read_pcm(req['source_audio'],1,30)
    sample=read_pcm(req['target_reference'],5,30)
    if not np.any(sample) or not np.any(audio):
        raise ValueError('silent_input_or_enrollment')
    import voxlock
    if voxlock.__version__ != VERSION:
        raise ValueError('unsupported_voxlock_version')
    # Local directory is mandatory; never invoke upstream download or live auto-enrolment.
    engine=voxlock.VoxLock(model_dir=str(root),precision='int8',threads=1)
    for session in (engine.enroll,engine.chunk):
        if session.get_providers()!=['CPUExecutionProvider']:
            raise ValueError('cpu_only_runtime_required')
    result=np.asarray(engine.isolate(audio,sample=sample))
    if result.shape!=audio.shape or not np.issubdtype(result.dtype,np.floating) or not np.isfinite(result).all():
        raise ValueError('invalid_model_output')
    if np.any(np.abs(result)>1):
        raise ValueError('output_overload')
    pcm=np.clip(np.rint(result*32768),-32768,32767).astype('<i2').tobytes()
    with Path(output).open('xb') as f:
        with wave.open(f,'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE);w.writeframes(pcm)
    return {'ok':True,'operation':'voice_isolation','model':MODEL,'target_speaker_extraction':True,
            'model_sha256':dict(zip(FILES,hashes)),'research_only':True,'production_ready':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model-dir',required=True);p.add_argument('--enroll-sha256',required=True);p.add_argument('--chunk-sha256',required=True)
    p.add_argument('--health',action='store_true');p.add_argument('--request');p.add_argument('--output')
    a=p.parse_args(argv); hashes=(a.enroll_sha256,a.chunk_sha256)
    try:
        if a.health:
            verify_models(a.model_dir,hashes)
            result={'ok':True,'operations':{'voice_isolation':{'ready':False,'target_speaker_extraction_ready':False,'offline_ready':False}},'research_only':True}
        elif a.request and a.output:
            result=run(a.request,a.output,a.model_dir,hashes)
        else:
            raise ValueError('request_and_output_required')
        print(json.dumps(result,allow_nan=False));return 0
    except Exception:
        print(json.dumps({'ok':False,'error':'candidate_failed','research_only':True}),file=sys.stderr);return 2


if __name__=='__main__':
    raise SystemExit(main())
