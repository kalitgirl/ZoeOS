"""Paired ASR intelligibility evaluation for local VoxLock research, never readiness."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unicodedata
import wave

from . import voxlock_candidate as candidate

CATEGORIES = ('competing_speech', 'music', 'noise', 'target_absent')
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')
MAX_JSON = 65536
MAX_WORDS = 500


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_json_key')
        result[key] = value
    return result


def _json(path):
    with Path(path).open('rb') as f:
        raw = f.read(MAX_JSON+1)
    if len(raw) > MAX_JSON:
        raise ValueError('json_too_large')
    return json.loads(raw, object_pairs_hook=_unique), hashlib.sha256(raw).hexdigest()


def _tokens(text):
    if not isinstance(text, str) or len(text) > 16000:
        raise ValueError('invalid_transcript')
    text = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    words = re.findall(r"[^\W_]+(?:'[^\W_]+)*", text, flags=re.UNICODE)
    if len(words) > MAX_WORDS:
        raise ValueError('transcript_word_limit')
    return words


def _distance(a, b):
    row = list(range(len(b)+1))
    for i, word in enumerate(a, 1):
        next_row = [i]
        for j, other in enumerate(b, 1):
            next_row.append(min(next_row[-1]+1, row[j]+1, row[j-1]+(word != other)))
        row = next_row
    return row[-1]


def _audio(root, name, minimum=1):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError('relative_wav_required')
    path = (root/name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('wav_outside_manifest')
    return candidate.read_pcm(path, minimum, 30)


def _wav(path, audio):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(candidate.RATE)
        w.writeframes((audio*32768).astype('<i2').tobytes())


def _asr(command, model, path, *, measured=False):
    # The trusted host configures the command. No shell or automatic network fallback.
    with tempfile.TemporaryDirectory(prefix='asr-input-') as temp, tempfile.TemporaryFile() as log:
        # Identical input filename for both arms, with no other case data.
        audio = Path(temp)/'input.wav'
        audio.write_bytes(path.read_bytes())
        start = time.perf_counter()
        subprocess.run([*command, str(audio)], stdin=subprocess.DEVNULL, stdout=log,
                       stderr=subprocess.DEVNULL, timeout=45, check=True)
        elapsed = time.perf_counter()-start
        log.seek(0); raw = log.read(MAX_JSON+1)
    if len(raw) > MAX_JSON:
        raise ValueError('asr_result_too_large')
    meta = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(meta, dict) or meta.get('ok') is not True or meta.get('model') != model:
        raise ValueError('asr_model_mismatch')
    tokens = _tokens(meta.get('text'))
    if not measured:
        return tokens
    perf = meta.get('performance')
    if not isinstance(perf,dict) or set(perf)!={'model_load_seconds','decode_seconds','peak_rss_bytes'}:
        raise ValueError('missing_performance_metadata')
    for k in ('model_load_seconds','decode_seconds'):
        if type(perf[k]) not in (int,float) or not math.isfinite(perf[k]) or perf[k]<0 or perf[k]>elapsed+0.1:
            raise ValueError('invalid_performance_metadata')
    if perf['model_load_seconds']+perf['decode_seconds']>elapsed+0.1:
        raise ValueError('invalid_performance_metadata')
    rss=perf['peak_rss_bytes']
    if rss is not None and (type(rss) is not int or rss<=0):
        raise ValueError('invalid_peak_rss')
    return tokens, {**perf,'wall_seconds':elapsed}


def evaluate(manifest, transcripts, directory, hashes, asr_command, asr_model, *, comparison=None):
    import numpy as np
    if not asr_command or not isinstance(asr_model, str) or not ID.fullmatch(asr_model):
        raise ValueError('explicit_asr_required')
    if comparison is not None:
        other_command,other_model=comparison
        if not other_command or not isinstance(other_model,str) or not ID.fullmatch(other_model) or other_model==asr_model:
            raise ValueError('distinct_comparison_backend_required')
    candidate.verify_models(directory, hashes)
    path = Path(manifest).resolve(strict=True)
    data, manifest_sha = _json(path)
    texts, transcript_sha = _json(transcripts)
    if (not isinstance(data,dict) or set(data) != {'schema_version','enrollment','cases'}
            or type(data['schema_version']) is not int or data['schema_version'] != 1
            or not isinstance(data['cases'],list) or not 1 <= len(data['cases']) <= 16
            or not isinstance(texts,dict)):
        raise ValueError('invalid_manifest')
    sample = _audio(path.parent, data['enrollment'], 5)
    if not np.any(sample):
        raise ValueError('silent_enrollment')
    cases, seen, mixes, total = [], set(), set(), 0
    for row in data['cases']:
        if (not isinstance(row,dict) or set(row) != {'id','category','reference','mixture'}
                or not isinstance(row['id'],str) or not ID.fullmatch(row['id']) or row['id'] in seen
                or row['category'] not in CATEGORIES or row['id'] not in texts):
            raise ValueError('invalid_case')
        seen.add(row['id'])
        ref = _audio(path.parent,row['reference']); mix = _audio(path.parent,row['mixture'])
        words = _tokens(texts[row['id']]); absent = row['category'] == 'target_absent'
        if (len(ref) != len(mix) or not np.any(mix) or absent != (not np.any(ref))
                or absent != (not words) or np.array_equal(mix, sample)
                or np.array_equal(ref, sample) or (not absent and np.array_equal(ref,mix))):
            raise ValueError('invalid_target_condition')
        digest = hashlib.sha256(mix.astype('<f4').tobytes()).hexdigest()
        total += len(mix)
        if digest in mixes or total > 120*candidate.RATE:
            raise ValueError('duplicate_mixture_or_duration_limit')
        mixes.add(digest); cases.append((row,words,mix))
    if set(texts) != seen:
        raise ValueError('transcript_case_mismatch')
    rows = []
    for row,words,mix in cases:
        result = {'id':row['id'],'category':row['category'],'reference_words':len(words)}
        try:
            with tempfile.TemporaryDirectory(prefix='voxlock-asr-eval-') as temp:
                root = Path(temp)
                source, enroll, output, req = [root/n for n in ('mixture.wav','enrollment.wav','isolated.wav','request.json')]
                _wav(source,mix); _wav(enroll,sample)
                req.write_text(json.dumps({'schema_version':1,'operation':'voice_isolation','mode':'target',
                    'source_audio':str(source),'target_reference':str(enroll),'sample_rate':candidate.RATE,
                    'cleanup':False,'keep_intermediates':False}),encoding='utf-8')
                meta = candidate.run(req,output,directory,hashes)
                if (meta.get('model') != candidate.MODEL or meta.get('ok') is not True
                        or meta.get('model_sha256') != dict(zip(candidate.FILES,hashes))
                        or meta.get('target_speaker_extraction') is not True):
                    raise ValueError('isolation_metadata_mismatch')
                isolated = candidate.read_pcm(output,1,30)
                if len(isolated) != len(mix):
                    raise ValueError('output_alignment_mismatch')
                # Both backends receive exactly the same snapshotted waveform pair.
                if comparison is None:
                    # Both calls receive audio only, not clean references or expected words.
                    before = _asr(asr_command,asr_model,source)
                    after = _asr(asr_command,asr_model,output)
                    result.update(status='measured', mixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                                  isolated_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                                  mixture_errors=_distance(words,before),isolated_errors=_distance(words,after),
                                  mixture_words=len(before),isolated_words=len(after))
                else:
                    result.update(mixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                                  isolated_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
                                  audio_seconds=len(mix)/candidate.RATE)
                    result['backends']={}
                    # Alternate first backend by case to reduce systematic order bias.
                    order=[(asr_model,asr_command),(other_model,other_command)]
                    if len(rows)%2: order.reverse()
                    for model,command in order:
                        try:
                            before,bperf=_asr(command,model,source,measured=True)
                            after,aperf=_asr(command,model,output,measured=True)
                            result['backends'][model]={'status':'measured',
                                'mixture_errors':_distance(words,before),'isolated_errors':_distance(words,after),
                                'mixture_words':len(before),'isolated_words':len(after),
                                'mixture_performance':bperf,'isolated_performance':aperf}
                        except Exception:
                            result['backends'][model]={'status':'failed'}
                    result['status']='measured' if all(v['status']=='measured' for v in result['backends'].values()) else 'failed'
        except Exception:
            result['status'] = 'failed'
        rows.append(result)
    present = [r for r in rows if r['category'] != 'target_absent']
    absent = [r for r in rows if r['category'] == 'target_absent']
    complete = all(r['status']=='measured' for r in rows)
    coverage = {c:sum(r['category']==c for r in rows) for c in CATEGORIES}
    if comparison is not None:
        summaries=None
        if complete and present and absent:
            summaries={}
            n=sum(r['reference_words'] for r in present)
            duration=sum(r['audio_seconds'] for r in rows)
            for model in (asr_model,other_model):
                a=[r['backends'][model] for r in present];z=[r['backends'][model] for r in absent]
                entry={'reference_words':n,'mixture_wer':sum(r['mixture_errors'] for r in a)/n,
                       'isolated_wer':sum(r['isolated_errors'] for r in a)/n,
                       'mixture_absent_words':sum(r['mixture_words'] for r in z),
                       'isolated_absent_words':sum(r['isolated_words'] for r in z)}
                for arm in ('mixture','isolated'):
                    perf=[r['backends'][model][arm+'_performance'] for r in rows]
                    rss=[p['peak_rss_bytes'] for p in perf]
                    entry[arm+'_performance']={'wall_real_time_factor':sum(p['wall_seconds'] for p in perf)/duration,
                        'decode_real_time_factor':sum(p['decode_seconds'] for p in perf)/duration,
                        'mean_model_load_seconds':sum(p['model_load_seconds'] for p in perf)/len(perf),
                        'max_peak_rss_bytes':max(rss) if all(v is not None for v in rss) else None}
                summaries[model]=entry
        return {'schema_version':1,'state':'measured_for_review' if complete and min(coverage.values())>=2 else 'incomplete_or_failed',
                'manifest_sha256':manifest_sha,'transcripts_sha256':transcript_sha,'model':candidate.MODEL,
                'model_sha256':dict(zip(candidate.FILES,hashes)), 'asr_models':[asr_model,other_model],
                'coverage':coverage,'cases':rows,'summaries':summaries,'shared_isolation_per_case':True,
                'measurement_scope':'fresh_process_offline','production_ready':False,'runtime_readiness_changed':False,
                'asr_model_identity_independently_verified':False}
    summary = None
    if complete and present and absent:
        n = sum(r['reference_words'] for r in present)
        summary = {'reference_words':n,'mixture_wer':sum(r['mixture_errors'] for r in present)/n,
                   'isolated_wer':sum(r['isolated_errors'] for r in present)/n,
                   'mixture_absent_words':sum(r['mixture_words'] for r in absent),
                   'isolated_absent_words':sum(r['isolated_words'] for r in absent)}
    return {'schema_version':1,'state':'measured_for_review' if complete and min(coverage.values())>=2 else 'incomplete_or_failed',
            'manifest_sha256':manifest_sha,'transcripts_sha256':transcript_sha,'model':candidate.MODEL,
            'model_sha256':dict(zip(candidate.FILES,hashes)),'asr_model':asr_model,'coverage':coverage,
            'cases':rows,'summary':summary,'production_ready':False,'runtime_readiness_changed':False,
            'asr_model_identity_independently_verified':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest');p.add_argument('transcripts');p.add_argument('directory');p.add_argument('asr_model')
    p.add_argument('--enroll-sha256',required=True);p.add_argument('--chunk-sha256',required=True)
    p.add_argument('--asr-command',nargs=argparse.REMAINDER,required=True)
    a=p.parse_args(argv)
    try:
        report=evaluate(a.manifest,a.transcripts,a.directory,(a.enroll_sha256,a.chunk_sha256),a.asr_command,a.asr_model)
        print(json.dumps(report,indent=2,allow_nan=False))
        return 0 if report['state']=='measured_for_review' else 3
    except Exception:
        print(json.dumps({'state':'benchmark_failed','production_ready':False}));return 2


if __name__=='__main__':
    raise SystemExit(main())
