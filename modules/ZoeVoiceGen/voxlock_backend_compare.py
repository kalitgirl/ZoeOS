"""Matched native and ONNX Whisper benchmark with one isolation run per case."""
import argparse
import json
import sys

from . import voxlock_asr_benchmark as benchmark
from . import voxlock_whisper_worker as native
from . import voxlock_onnx_whisper_worker as onnx


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest');p.add_argument('transcripts');p.add_argument('directory')
    for name in ('enroll-sha256','chunk-sha256','native-checkpoint','native-sha256','whisper-version',
                 'onnx-directory','onnx-manifest','onnx-manifest-sha256'):
        p.add_argument('--'+name,required=True)
    a=p.parse_args(argv)
    try:
        n=native.model_id(a.native_sha256,a.whisper_version);o=onnx.model_id(a.onnx_manifest_sha256)
        nc=[sys.executable,'-m','modules.ZoeVoiceGen.voxlock_whisper_worker','--checkpoint',a.native_checkpoint,
            '--checkpoint-sha256',a.native_sha256,'--whisper-version',a.whisper_version]
        oc=[sys.executable,'-m','modules.ZoeVoiceGen.voxlock_onnx_whisper_worker','--directory',a.onnx_directory,
            '--manifest',a.onnx_manifest,'--manifest-sha256',a.onnx_manifest_sha256]
        report=benchmark.evaluate(a.manifest,a.transcripts,a.directory,(a.enroll_sha256,a.chunk_sha256),nc,n,comparison=(oc,o))
        print(json.dumps(report,indent=2,allow_nan=False))
        return 0 if report['state']=='measured_for_review' else 3
    except Exception:
        print(json.dumps({'state':'benchmark_failed','production_ready':False}));return 2


if __name__=='__main__': raise SystemExit(main())
