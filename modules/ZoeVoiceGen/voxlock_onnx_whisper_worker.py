"""Pinned local ONNX Whisper evaluation profile; no live readiness changes."""
import argparse
import contextlib
import hashlib
from importlib import metadata
import json
from pathlib import Path
import re
import sys
import time

from .voxlock_asr_metrics import peak_rss_bytes

from .voxlock_candidate import read_pcm
from .voxlock_asr_benchmark import _unique

REQUIRED = {'config.json','preprocessor_config.json','encoder_model.onnx','decoder_model.onnx'}
PACKAGES = {'numpy','onnxruntime','transformers','optimum','optimum-onnx'}
MAX_TOTAL = 8 * 1024**3
MAX_MANIFEST = 65536


def model_id(digest):
    if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):
        raise ValueError('trusted_manifest_sha256_required')
    return 'whisper-onnx-cpu-v1-'+digest


def verify(directory, manifest, digest):
    model_id(digest)
    root = Path(directory).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError('local_model_directory_required')
    root = root.resolve(strict=True)
    with Path(manifest).open('rb') as f:
        raw = f.read(MAX_MANIFEST+1)
    if len(raw)>MAX_MANIFEST or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError('manifest_digest_mismatch')
    data = json.loads(raw,object_pairs_hook=_unique)
    if (not isinstance(data,dict) or set(data)!={'schema_version','files','packages'}
            or type(data['schema_version']) is not int or data['schema_version']!=1
            or not isinstance(data['files'],dict) or not REQUIRED.issubset(data['files'])
            or len(data['files'])>64 or not isinstance(data['packages'],dict)
            or set(data['packages'])!=PACKAGES):
        raise ValueError('invalid_model_manifest')
    for name,expected in data['packages'].items():
        if not isinstance(expected,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}',expected) or metadata.version(name)!=expected:
            raise ValueError('runtime_version_mismatch')
    if {p.name for p in root.iterdir()}!=set(data['files']):
        raise ValueError('model_file_set_mismatch')
    total=0
    for name,expected in data['files'].items():
        if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}',name)
                or not isinstance(expected,str) or not re.fullmatch(r'[0-9a-f]{64}',expected)):
            raise ValueError('invalid_asset_entry')
        path=root/name
        if path.is_symlink() or not path.is_file():
            raise ValueError('invalid_asset_path')
        size=path.stat().st_size; total+=size
        if not size or total>MAX_TOTAL:
            raise ValueError('model_size_invalid')
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
                raise ValueError('asset_digest_mismatch')
    return root,data['packages']


def transcribe(directory,manifest,digest,audio):
    root,versions=verify(directory,manifest,digest)
    pcm=read_pcm(audio,1,30)  # Silence must reach the recognizer.
    start=time.perf_counter()
    from zoeos_integration.zoespeech_onnx import OnnxWhisper
    decoder=OnnxWhisper(str(root))
    for part in (decoder.model.encoder,decoder.model.decoder):
        if part.session.get_providers()!=['CPUExecutionProvider']:
            raise ValueError('cpu_only_runtime_required')
    cfg=decoder.model.generation_config
    cfg.do_sample=False; cfg.num_beams=1; cfg.num_return_sequences=1
    loaded=time.perf_counter()
    result=decoder.transcribe(pcm,language='en')
    decoded=time.perf_counter()
    if not isinstance(result,dict) or not isinstance(result.get('text'),str) or len(result['text'])>16000:
        raise ValueError('invalid_whisper_output')
    return {'ok':True,'model':model_id(digest),'text':result['text'].strip(),
            'manifest_sha256':digest,'packages':versions,'decoding_profile':'onnx_cpu_v1','research_only':True,
            'performance':{'model_load_seconds':loaded-start,'decode_seconds':decoded-loaded,
                           'peak_rss_bytes':peak_rss_bytes()}}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',required=True);p.add_argument('--manifest',required=True)
    p.add_argument('--manifest-sha256',required=True);p.add_argument('audio')
    a=p.parse_args(argv)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result=transcribe(a.directory,a.manifest,a.manifest_sha256,a.audio)
        print(json.dumps(result,allow_nan=False));return 0
    except Exception:
        print(json.dumps({'ok':False,'error':'onnx_whisper_worker_failed'}),file=sys.stderr);return 2


if __name__=='__main__':
    raise SystemExit(main())
