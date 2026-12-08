"""Offline target-extraction benchmark; never changes runtime readiness."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time
import wave

from .research_eval import isolation_metrics

RATE = 16000
MAX_FRAMES = 30 * RATE
MAX_WAV = 2 * MAX_FRAMES + 65536
CATEGORIES = ('competing_speech', 'music', 'noise', 'target_absent')
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_key')
        result[key] = value
    return result


def _json(raw):
    return json.loads(raw, object_pairs_hook=_unique)


def _wav(raw):
    if len(raw) > MAX_WAV:
        raise ValueError('wav_too_large')
    with wave.open(io.BytesIO(raw), 'rb') as w:
        n = w.getnframes()
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE) or not RATE <= n <= MAX_FRAMES:
            raise ValueError('bounded_mono_16khz_pcm16_required')
        pcm = w.readframes(n)
    if len(pcm) != n*2:
        raise ValueError('truncated_wav')
    return struct.unpack(f'<{n}h', pcm)


def _read(root, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError('relative_wav_path_required')
    path = (root/name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('wav_outside_manifest_root')
    with path.open('rb') as handle:
        raw = handle.read(MAX_WAV+1)
    return raw, _wav(raw)


def _energy(samples):
    return math.fsum(x*x for x in samples)


def _gain(reference, output):
    a, b = _energy(reference), _energy(output)
    return max(-120., min(120., 10*math.log10(b/a))) if b else -120.


def _case(root, row, enrollment):
    if (not isinstance(row, dict) or set(row) != {'id','category','reference','mixture'}
            or not isinstance(row['id'], str) or not ID.fullmatch(row['id'])
            or row['category'] not in CATEGORIES):
        raise ValueError('invalid_case')
    ref_raw, ref = _read(root, row['reference'])
    mix_raw, mix = _read(root, row['mixture'])
    if len(ref) != len(mix) or not any(mix) or ref == enrollment or mix == enrollment:
        raise ValueError('invalid_alignment_or_enrollment_reuse')
    absent = row['category'] == 'target_absent'
    if absent != (not any(ref)) or (not absent and ref == mix):
        raise ValueError('invalid_target_condition')
    return row, ref_raw, ref, mix_raw, mix


def _invoke(command, model, source, enrollment, frames):
    with tempfile.TemporaryDirectory(prefix='zoe-isolation-eval-') as temp:
        root = Path(temp)
        src, ref, out, req = [root/n for n in ('source.wav','reference.wav','output.wav','request.json')]
        src.write_bytes(source); ref.write_bytes(enrollment)
        req.write_text(json.dumps({'schema_version':1,'operation':'voice_isolation','mode':'target',
            'source_audio':str(src),'target_reference':str(ref),'sample_rate':RATE,
            'cleanup':False,'keep_intermediates':False}), encoding='utf-8')
        with tempfile.TemporaryFile() as log:
            start = time.perf_counter()
            subprocess.run([*command,'--request',str(req),'--output',str(out)], stdin=subprocess.DEVNULL,
                           stdout=log, stderr=subprocess.DEVNULL, timeout=45, check=True)
            elapsed = time.perf_counter()-start
            log.seek(0); metadata = log.read(65537)
        if len(metadata)>65536:
            raise ValueError('metadata_too_large')
        meta = _json(metadata)
        if (not isinstance(meta,dict) or meta.get('ok') is not True or meta.get('operation')!='voice_isolation'
                or meta.get('model')!=model or meta.get('target_speaker_extraction') is not True):
            raise ValueError('unexpected_backend_result')
        if out.is_symlink() or not out.is_file():
            raise ValueError('missing_output')
        with out.open('rb') as handle:
            raw = handle.read(MAX_WAV+1)
        samples = _wav(raw)
        if len(samples)!=frames:
            raise ValueError('output_alignment_mismatch')
        return samples, hashlib.sha256(raw).hexdigest(), elapsed


def evaluate(manifest, command, model):
    """Run an explicitly trusted local CLI; not a sandbox or readiness attestation."""
    if not isinstance(model,str) or not ID.fullmatch(model) or not command:
        raise ValueError('explicit_backend_required')
    manifest = Path(manifest).resolve()
    with manifest.open('rb') as handle:
        raw = handle.read(65537)
    if len(raw)>65536:
        raise ValueError('manifest_too_large')
    data = _json(raw)
    if (not isinstance(data,dict) or set(data)!={'schema_version','enrollment','cases'}
            or type(data['schema_version']) is not int or data['schema_version']!=1
            or not isinstance(data['cases'],list) or not 1<=len(data['cases'])<=16):
        raise ValueError('invalid_manifest')
    enrollment_raw, enrollment = _read(manifest.parent,data['enrollment'])
    if len(enrollment)<5*RATE or not any(enrollment):
        raise ValueError('invalid_enrollment')
    cases, total_frames = [], 0
    for row in data['cases']:
        case = _case(manifest.parent,row,enrollment)
        total_frames += len(case[4])
        if total_frames > 120*RATE:
            raise ValueError('benchmark_duration_limit')
        cases.append(case)
    if len({r[0]['id'] for r in cases})!=len(cases) or len({r[4] for r in cases})!=len(cases):
        raise ValueError('duplicate_case_or_mixture')
    rows=[]
    for row,ref_raw,ref,mix_raw,mix in cases:
        result={'id':row['id'],'category':row['category'],
                'reference_sha256':hashlib.sha256(ref_raw).hexdigest(),
                'mixture_sha256':hashlib.sha256(mix_raw).hexdigest()}
        try:
            output,digest,elapsed = _invoke(command,model,mix_raw,enrollment_raw,len(mix))
            result.update(output_sha256=digest,elapsed_seconds=elapsed,real_time_factor=elapsed/(len(mix)/RATE))
            if row['category']=='target_absent':
                metrics=isolation_metrics(ref,mix,output)
                passed=metrics['attenuation_db']>=20
            elif not any(output):
                metrics={'target_state':'present','si_sdri_db':None,'output_gain_db':-120.}
                passed=False
            else:
                metrics=isolation_metrics(ref,mix,output)
                metrics['output_gain_db']=_gain(ref,output)
                passed=metrics['si_sdri_db']>=3 and -12<=metrics['output_gain_db']<=6
            result.update(metrics=metrics,quality_criteria_met=passed,status='measured')
        except (OSError,ValueError,TypeError,OverflowError,RecursionError,EOFError,wave.Error,subprocess.SubprocessError):
            result.update(status='failed',quality_criteria_met=False)
        rows.append(result)
    coverage={c:sum(r['category']==c for r in rows) for c in CATEGORIES}
    return {'schema_version':1,'model':model,'manifest_sha256':hashlib.sha256(raw).hexdigest(),
            'enrollment_sha256':hashlib.sha256(enrollment_raw).hexdigest(),'coverage':coverage,'cases':rows,
            'state':'criteria_met_for_review' if min(coverage.values())>=2 and all(r['quality_criteria_met'] for r in rows) else 'criteria_not_met_or_incomplete',
            'criteria':{'min_cases_per_category':2,'min_si_sdri_db':3,'output_gain_db_range':[-12,6],'min_absent_attenuation_db':20},
            'asr_intelligibility_measured':False,'backend_independently_verified':False,'runtime_readiness_changed':False,'production_ready':False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest'); parser.add_argument('model'); parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args(argv)
    command=args.command[1:] if args.command[:1]==['--'] else args.command
    try:
        result=evaluate(args.manifest,command,args.model)
    except (OSError,ValueError,TypeError,OverflowError,RecursionError,EOFError,wave.Error):
        parser.error('invalid or unavailable isolation benchmark inputs')
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result['state']=='criteria_met_for_review' else 3


if __name__=='__main__':
    raise SystemExit(main())
