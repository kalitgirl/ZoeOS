"""Explicit offline benchmark of the existing local isolation bridge; never enables it."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import time
import wave
from . import zoespeech_isolation as isolation
from modules.ZoeVoiceGen.research_eval import isolation_metrics

CATEGORIES = ('clean', 'competing_speaker', 'music', 'noise', 'target_absent')
MAX_BYTES = 65536
MAX_FRAMES = 4 * isolation.RATE
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')
SHA = re.compile(r'[0-9a-f]{64}')


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _wav(root, name, digest):
    if not isinstance(name, str) or not 1 <= len(name) <= 240 or Path(name).is_absolute():
        raise ValueError('relative_wav_required')
    path = (root / name).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError('wav_outside_corpus_or_missing')
    with path.open('rb') as stream:
        raw = stream.read(MAX_FRAMES*2+65537)
    if len(raw) > MAX_FRAMES*2+65536 or _digest(raw) != digest:
        raise ValueError('wav_size_or_digest_mismatch')
    with wave.open(io.BytesIO(raw), 'rb') as audio:
        n = audio.getnframes()
        if (audio.getnchannels() != 1 or audio.getsampwidth() != 2 or
                audio.getframerate() != isolation.RATE or not isolation.RATE <= n <= MAX_FRAMES):
            raise ValueError('expected_one_to_four_seconds_mono_pcm16')
        pcm = audio.readframes(n)
        if len(pcm) != n*2:
            raise ValueError('truncated_audio')
    return pcm


def _load(raw, root):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('invalid_manifest_size')
    data = json.loads(raw, object_pairs_hook=isolation._unique)
    if (not isinstance(data, dict) or set(data) != {'schema_version','fixture_kind','model','cases'} or
            type(data['schema_version']) is not int or data['schema_version'] != 1 or
            data['fixture_kind'] not in ('synthetic','authorised_recordings') or
            not isinstance(data['model'], str) or not 1 <= len(data['model']) <= 128 or
            not isinstance(data['cases'], list) or not 1 <= len(data['cases']) <= 12):
        raise ValueError('invalid_manifest')
    seen, mixtures, cases = set(), set(), []
    for row in data['cases']:
        if (not isinstance(row, dict) or set(row) != {'id','group','category','reference','mixture','reference_sha256','mixture_sha256'} or
                not _matches(ID,row['id']) or not _matches(ID,row['group']) or row['category'] not in CATEGORIES or
                not _matches(SHA,row['reference_sha256']) or not _matches(SHA,row['mixture_sha256']) or row['id'] in seen):
            raise ValueError('invalid_or_duplicate_case')
        reference = _wav(root,row['reference'],row['reference_sha256'])
        mixture = _wav(root,row['mixture'],row['mixture_sha256'])
        pcm_hash = _digest(mixture)
        if (pcm_hash in mixtures or len(reference) != len(mixture) or not any(mixture) or
                (not any(reference)) != (row['category'] == 'target_absent')):
            raise ValueError('duplicate_or_invalid_aligned_audio')
        seen.add(row['id']); mixtures.add(pcm_hash)
        cases.append((row,reference,mixture))
    return data,cases


def _samples(pcm):
    return list(struct.unpack(f'<{len(pcm)//2}h',pcm))


def evaluate(raw, root):
    """Runs only a host-enabled bridge. Metrics are descriptive, not attestation."""
    data,cases = _load(raw,Path(root).resolve())
    config = isolation.configuration()
    if config['enabled'] and os.environ.get('ZOEOS_SPEECH_ISOLATION_MODEL','').strip() != data['model']:
        raise ValueError('configured_model_mismatch')
    results = []
    for row,reference,mixture in cases:
        item = {k:row[k] for k in ('id','group','category','reference_sha256','mixture_sha256')}
        duration = len(mixture)/(2*isolation.RATE)
        item.update(duration_seconds=duration,status='not_run')
        if config['enabled'] and config['configured']:
            start = time.perf_counter()
            try:
                output = isolation.isolate(mixture)
                elapsed = time.perf_counter()-start
                if not isinstance(output,bytes) or len(output) != len(mixture) or not any(output):
                    raise ValueError('invalid_isolation_output')
                metrics = isolation_metrics(_samples(reference),_samples(mixture),_samples(output))
                if row['category'] == 'target_absent':
                    quality = metrics['attenuation_db'] >= 20
                elif row['category'] == 'clean':
                    quality = metrics['output_si_sdr_db'] >= 20
                else:
                    quality = metrics['si_sdri_db'] >= 3 and metrics['output_si_sdr_db'] >= 0
                item.update(status='measured',metrics=metrics,output_pcm_sha256=_digest(output),
                            elapsed_seconds=elapsed,real_time_factor=elapsed/duration,
                            quality_criterion_met=quality,latency_criterion_met=elapsed<=duration)
            except (RuntimeError,ValueError,TypeError,OverflowError):
                item.update(status='failed',elapsed_seconds=time.perf_counter()-start)
        results.append(item)
    coverage = {c:len({r['group'] for r in results if r['category']==c}) for c in CATEGORIES}
    state = ('not_run' if not config['enabled'] or not config['configured'] else
             'failed_or_incomplete' if any(r['status']!='measured' for r in results) else
             'criteria_not_met' if any(not r['quality_criterion_met'] or not r['latency_criterion_met'] for r in results) else
             'insufficient_coverage' if min(coverage.values())<2 else 'criteria_met_for_review')
    return {'schema_version':1,'manifest_sha256':_digest(raw),'model':data['model'],
            'fixture_kind':data['fixture_kind'],'state':state,'distinct_groups':coverage,'cases':results,
            'backend_identity_verified':False,'corpus_labels_verified':False,'speaker_accuracy_verified':False,
            'intelligibility_measured':False,'cpu_only_verified':False,'production_ready':False,
            'runtime_readiness_changed':False}


def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    args=parser.parse_args(argv)
    try:
        with args.manifest.open('rb') as stream:
            raw=stream.read(MAX_BYTES+1)
        report=evaluate(raw,args.manifest.parent)
    except (OSError,ValueError,TypeError,RecursionError,wave.Error,EOFError):
        parser.error('invalid benchmark manifest or corpus')
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['state']=='criteria_met_for_review' else 3


if __name__=='__main__':
    raise SystemExit(main())
