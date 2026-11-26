"""Explicit, checksum-pinned installation of research-only VoxLock assets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from .voxlock_candidate import FILES, MAX_MODEL_BYTES, verify_models

REPO = 'arbazsiddiqui/voxlock'
REVISION = '2413b292bc2c337bfc19a9802aaf3e011e68e9c4'
SUBFOLDER = 'onnx/v2'


def _download(name, cache):
    from huggingface_hub import hf_hub_download
    return Path(hf_hub_download(repo_id=REPO, filename=name, subfolder=SUBFOLDER,
                                revision=REVISION, cache_dir=cache, token=False))


def _copy(source, destination, expected):
    digest = hashlib.sha256()
    size = 0
    with source.open('rb') as src, destination.open('xb') as dst:
        while chunk := src.read(1024*1024):
            size += len(chunk)
            if size > MAX_MODEL_BYTES:
                raise ValueError('model_too_large')
            digest.update(chunk)
            dst.write(chunk)
    if not size or digest.hexdigest() != expected:
        raise ValueError('model_digest_mismatch')
    return size


def provision(destination, hashes, *, source=None, download=False):
    """Publish both verified assets together; no default network access."""
    if len(hashes) != len(FILES) or any(not isinstance(h,str) or not re.fullmatch(r'[0-9a-f]{64}',h) for h in hashes):
        raise ValueError('explicit_sha256_required')
    if (source is None) == (download is not True):
        raise ValueError('choose_local_source_or_explicit_download')
    dst = Path(destination)
    parent = dst.parent.resolve(strict=True)
    dst = parent/dst.name
    if not dst.name or dst.exists() or dst.is_symlink():
        raise FileExistsError('destination_exists')
    source = Path(source).resolve(strict=True) if source is not None else None
    if source is not None and not source.is_dir():
        raise ValueError('invalid_source_directory')
    # Cooperative lock for concurrent invocations; parent must be trusted.
    lock = parent/('.'+dst.name+'.provision.lock')
    lock.mkdir(mode=0o700)
    try:
        if dst.exists() or dst.is_symlink():
            raise FileExistsError('destination_exists')
        with tempfile.TemporaryDirectory(prefix='.voxlock-stage-',dir=parent) as temp:
            stage = Path(temp)/'model'
            stage.mkdir(mode=0o700)
            files = {}
            for name, digest in zip(FILES,hashes):
                path = _download(name, str(Path(temp)/'cache')) if download else source/name
                if not path.is_file() or (not download and path.is_symlink()):
                    raise ValueError('invalid_source_model')
                files[name] = {'sha256':digest,'bytes':_copy(path,stage/name,digest)}
            verify_models(stage,hashes)
            report = {'schema_version':1,'repo':REPO,'revision':REVISION,'subfolder':SUBFOLDER,
                      'files':files,'source':'download' if download else 'local_import',
                      'research_only':True,'production_ready':False,'inference_tested':False}
            (stage/'provision.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
            if dst.exists() or dst.is_symlink():
                raise FileExistsError('destination_exists')
            os.rename(stage,dst)
            return report
    finally:
        lock.rmdir()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination');p.add_argument('--enroll-sha256',required=True);p.add_argument('--chunk-sha256',required=True)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--source-dir');group.add_argument('--download',action='store_true')
    a=p.parse_args(argv)
    try:
        print(json.dumps(provision(a.destination,(a.enroll_sha256,a.chunk_sha256),source=a.source_dir,download=a.download),indent=2))
        return 0
    except Exception:
        p.exit(2,'Provisioning failed; check source, trusted digests, network and destination.\n')


if __name__=='__main__':
    raise SystemExit(main())
