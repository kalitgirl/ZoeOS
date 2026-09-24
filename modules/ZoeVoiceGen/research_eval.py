"""Offline research measurements. No model loading, network, or readiness changes.

Inputs are caller-supplied observations, not independently attested experiments.
SI-SDR is zero-mean and capped at +/-120 dB for finite JSON serialization.
Speaker cosine similarity is descriptive, not proof of identity or anonymity.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys
import struct
import wave

INPUT_SCHEMA = 'zoevoicegen.research_evidence.v1'
REPORT_SCHEMA = 'zoevoicegen.research_report.v1'
TRANSFORMS = ('baseline', 'self_vc', 'resample', 'lossy_codec', 'noise', 'cleanup')
OPERATIONS = ('native_tts', 'quick_clone_tts', 'voice_conversion', 'partial_edit')
MAX_ITEMS = 100_000
MAX_SAMPLES = 480_000
MAX_JSON_BYTES = 8 * 1024 * 1024


def _number(value, *, low=None, high=None):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('finite_number_required')
    if (low is not None and value < low) or (high is not None and value > high):
        raise ValueError('number_out_of_range')
    return float(value)


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError('nonempty_short_identifier_required')
    return value


def _rows(value):
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise ValueError('bounded_list_required')
    if any(not isinstance(row, dict) for row in value):
        raise ValueError('object_rows_required')
    return value


def _vector(value):
    if not isinstance(value, (list, tuple)) or not 2 <= len(value) <= MAX_SAMPLES:
        raise ValueError('bounded_vector_required')
    return [_number(x) for x in value]


def _aligned(*vectors):
    values = [_vector(v) for v in vectors]
    if len({len(v) for v in values}) != 1:
        raise ValueError('aligned_equal_length_vectors_required')
    return values


def _normalise(values, *, zero_mean=False):
    scale = max(abs(x) for x in values)
    if not scale:
        raise ValueError('zero_energy_signal')
    values = [x / scale for x in values]
    if zero_mean:
        mean = math.fsum(values) / len(values)
        values = [x - mean for x in values]
    norm = math.sqrt(math.fsum(x*x for x in values))
    if not norm:
        raise ValueError('zero_energy_signal')
    return [x / norm for x in values]


def _db_ratio(numerator, denominator):
    if numerator == denominator == 0:
        raise ValueError('undefined_energy_ratio')
    if numerator == 0:
        return -120.
    if denominator == 0:
        return 120.
    return max(-120., min(120., 10*(math.log10(numerator) - math.log10(denominator))))


def si_sdr(reference, estimate):
    """Le Roux et al. SI-SDR; explicit alignment, no truncation or shifting."""
    reference, estimate = _aligned(reference, estimate)
    reference = _normalise(reference, zero_mean=True)
    estimate = _normalise(estimate, zero_mean=True)
    alpha = math.fsum(a*b for a, b in zip(reference, estimate))
    target = [alpha*x for x in reference]
    residual = [a-b for a, b in zip(estimate, target)]
    return _db_ratio(math.fsum(x*x for x in target), math.fsum(x*x for x in residual))


def isolation_metrics(reference, mixture, estimate):
    reference, mixture, estimate = _aligned(reference, mixture, estimate)
    if not any(reference):
        scale = max(abs(x) for x in mixture + estimate)
        if not scale:
            raise ValueError('silent_mixture_has_no_attenuation_baseline')
        attenuation = _db_ratio(math.fsum((x/scale)**2 for x in mixture),
                                math.fsum((x/scale)**2 for x in estimate))
        return {'target_state':'absent', 'si_sdri_db':None, 'attenuation_db':attenuation,
                'production_ready':False}
    before, after = si_sdr(reference, mixture), si_sdr(reference, estimate)
    return {'target_state':'present', 'mixture_si_sdr_db':before, 'output_si_sdr_db':after,
            'si_sdri_db':after-before, 'attenuation_db':None, 'production_ready':False}


def isolation_from_wavs(reference: Path, mixture: Path, estimate: Path):
    """Measure aligned mono PCM16 WAVs. Never resample, trim or downmix silently."""
    samples, rates, fingerprints = [], [], []
    for value in (reference, mixture, estimate):
        with Path(value).open('rb') as stream:
            raw = stream.read(2*MAX_SAMPLES + 65537)
        if len(raw) > 2*MAX_SAMPLES + 65536:
            raise ValueError('wav_too_large')
        import io
        try:
            with wave.open(io.BytesIO(raw), 'rb') as stream:
                if stream.getnchannels() != 1 or stream.getsampwidth() != 2:
                    raise ValueError('mono_pcm16_wav_required')
                frames, rate = stream.getnframes(), stream.getframerate()
                if not 2 <= frames <= MAX_SAMPLES or not 8000 <= rate <= 192000:
                    raise ValueError('bounded_audio_required')
                data = stream.readframes(frames)
                if len(data) != frames*2: raise ValueError('truncated_wav')
        except (wave.Error, EOFError) as exc:
            raise ValueError('invalid_wav') from exc
        samples.append(list(struct.unpack(f'<{frames}h', data)))
        rates.append(rate)
        fingerprints.append(hashlib.sha256(raw).hexdigest())
    if len(set(rates)) != 1: raise ValueError('sample_rate_mismatch')
    return {**isolation_metrics(*samples), 'sample_rate':rates[0],
            'input_sha256':dict(zip(('reference','mixture','estimate'), fingerprints))}


def identity_metrics(source, target, converted):
    source, target, converted = [_normalise(v) for v in _aligned(source, target, converted)]
    def cosine(a, b):
        return max(-1., min(1., math.fsum(x*y for x, y in zip(a, b))))
    src, tgt = cosine(source, converted), cosine(target, converted)
    return {'source_cosine':src, 'target_cosine':tgt,
            'target_minus_source_cosine':tgt-src, 'anonymity_verified':False}


def word_error_rate(reference, hypothesis):
    """Case-sensitive, whitespace-token WER; normalization belongs to the caller."""
    if not isinstance(reference, str) or not isinstance(hypothesis, str):
        raise ValueError('transcripts_must_be_text')
    a, b = reference.split(), hypothesis.split()
    if not a or max(len(a), len(b)) > 2000:
        raise ValueError('nonempty_reference_and_bounded_transcripts_required')
    previous = list(range(len(b)+1))
    for i, word in enumerate(a, 1):
        current = [i]
        for j, other in enumerate(b, 1):
            current.append(min(current[-1]+1, previous[j]+1, previous[j-1]+(word != other)))
        previous = current
    return previous[-1]/len(a)


def watermark_independence(rows, threshold=.5):
    """Paired 2x2 origin/marking matrix; no detector is executed here."""
    threshold = _number(threshold, low=0, high=1)
    cells = {f'{origin}/{mark}': [] for origin in ('authentic','synthetic')
             for mark in ('unmarked','marked')}
    pairs = defaultdict(dict)
    for row in _rows(rows):
        origin, marked = row.get('origin'), row.get('marked')
        if origin not in ('authentic','synthetic') or type(marked) is not bool:
            raise ValueError('explicit_origin_and_boolean_mark_required')
        key = (origin, _text(row.get('pair_id')))
        if marked in pairs[key]:
            raise ValueError('duplicate_pair_member')
        score = _number(row.get('synthetic_score'), low=0, high=1)
        prediction = score >= threshold
        pairs[key][marked] = prediction
        cells[f'{origin}/{"marked" if marked else "unmarked"}'].append(prediction != (origin == 'synthetic'))
    counts = [len(v) for v in cells.values()]
    complete = bool(rows) and min(counts) > 0 and len(set(counts)) == 1 and all(len(v) == 2 for v in pairs.values())
    paired = [p[False] != p[True] for p in pairs.values() if len(p) == 2]
    flips = sum(paired)/len(paired) if paired else None
    return {'status':'measured' if complete else 'incomplete',
            'shortcut_check':('fail' if flips else 'pass') if complete else 'not_run',
            'threshold':threshold, 'paired_flip_rate':flips, 'paired_count':len(paired),
            'cells':{k:{'count':len(v), 'error_rate':sum(v)/len(v) if v else None} for k,v in cells.items()},
            'production_ready':False}


def watermark_robustness(rows, max_ber=.05):
    """Measure payload BER and detection after supplied, paired transformations."""
    max_ber = _number(max_ber, low=0, high=1)
    by_transform = {name:{} for name in TRANSFORMS}
    payloads = {}
    for row in _rows(rows):
        name, case = row.get('transform'), _text(row.get('case_id'))
        if name not in by_transform or case in by_transform[name]:
            raise ValueError('unknown_transform_or_duplicate_case')
        expected, recovered = row.get('expected_bits'), row.get('recovered_bits')
        if (not isinstance(expected, str) or not isinstance(recovered, str) or
                not 1 <= len(expected) <= 4096 or len(expected) != len(recovered) or
                set(expected+recovered) - {'0','1'} or type(row.get('detected')) is not bool):
            raise ValueError('equal_nonempty_bitstrings_and_boolean_detection_required')
        if case in payloads and payloads[case] != expected:
            raise ValueError('payload_changed_across_transformations')
        payloads[case] = expected
        ber = sum(a != b for a,b in zip(expected, recovered))/len(expected)
        by_transform[name][case] = {'ber':ber, 'detected':row['detected']}
    baseline = set(by_transform['baseline'])
    complete = bool(baseline) and all(set(v) == baseline for v in by_transform.values())
    summary = {}
    for name, cases in by_transform.items():
        values = list(cases.values())
        summary[name] = {'count':len(values),
                         'mean_ber':sum(v['ber'] for v in values)/len(values) if values else None,
                         'worst_ber':max((v['ber'] for v in values), default=None),
                         'detection_rate':sum(v['detected'] for v in values)/len(values) if values else None}
    passed = all(v['detected'] and v['ber'] <= max_ber for cases in by_transform.values() for v in cases.values())
    return {'status':'measured' if complete else 'incomplete', 'max_ber':max_ber,
            'robustness_check':('pass' if passed else 'fail') if complete else 'not_run',
            'transforms':summary, 'production_ready':False}


def manipulation_coverage(rows):
    groups = {op:[] for op in OPERATIONS}
    seen = set()
    for row in _rows(rows):
        op, case = row.get('operation'), _text(row.get('case_id'))
        if op not in groups or (op,case) in seen:
            raise ValueError('unknown_operation_or_duplicate_case')
        seen.add((op,case))
        if row.get('status') not in ('measured','failed','not_run') or row.get('provenance') not in ('match','mismatch','not_run'):
            raise ValueError('explicit_measurement_and_provenance_status_required')
        groups[op].append(row)
    missing = [op for op,v in groups.items() if not v or any(r['status']=='not_run' or r['provenance']=='not_run' for r in v)]
    failed = any(r['status']=='failed' or r['provenance']=='mismatch' for v in groups.values() for r in v)
    return {'status':'failed' if failed else ('incomplete' if missing else 'measured'),
            'missing':missing, 'counts':{op:len(v) for op,v in groups.items()}, 'production_ready':False}


def _context(section):
    context = section.get('context')
    if not isinstance(context, dict) or not context:
        raise ValueError('measurement_context_with_pinned_backends_required')
    for name, backend in context.items():
        _text(name)
        if not isinstance(backend, dict):
            raise ValueError('backend_identity_required')
        _text(backend.get('name')); _text(backend.get('revision'))
    return context


def evaluate(evidence):
    if not isinstance(evidence, dict) or evidence.get('schema') != INPUT_SCHEMA:
        raise ValueError('unsupported_evidence_schema')
    names = ('watermark_independence','watermark_robustness','identity_leakage','isolation','manipulation_coverage')
    if set(evidence) - {'schema', *names}:
        raise ValueError('unknown_evidence_section')
    experiments = {}
    for name in names:
        section = evidence.get(name)
        if section is None:
            experiments[name] = {'status':'not_run', 'reason':'no_measurements_supplied'}
            continue
        if not isinstance(section, dict) or set(section) != {'context','cases'}:
            raise ValueError('section_requires_context_and_cases')
        rows = _rows(section['cases'])
        if not rows:
            experiments[name] = {'status':'not_run', 'reason':'no_measurements_supplied'}
            continue
        context = _context(section)
        required_context = {
            'watermark_independence':{'detector','watermark'},
            'watermark_robustness':{'watermark','converter','transforms'},
            'identity_leakage':{'converter','embedding_model'},
            'isolation':{'separator'},
            'manipulation_coverage':{'generator','provenance_verifier'},
        }
        if not required_context[name].issubset(context):
            raise ValueError('required_backend_roles_missing')
        if name == 'watermark_independence': result = watermark_independence(rows)
        elif name == 'watermark_robustness': result = watermark_robustness(rows)
        elif name == 'manipulation_coverage': result = manipulation_coverage(rows)
        else:
            cases, seen = [], set()
            for row in rows:
                case = _text(row.get('case_id'))
                if case in seen: raise ValueError('duplicate_case_id')
                seen.add(case)
                if name == 'identity_leakage':
                    if 'embedding_model' not in context: raise ValueError('embedding_model_revision_required')
                    metrics = identity_metrics(row.get('source'), row.get('target'), row.get('converted'))
                else:
                    if row.get('operation') not in ('cleanup','music_separation','target_speaker_extraction'):
                        raise ValueError('explicit_isolation_operation_required')
                    if type(row.get('sample_rate')) is not int or not 8000 <= row['sample_rate'] <= 192000:
                        raise ValueError('common_sample_rate_required')
                    metrics = isolation_metrics(row.get('reference'), row.get('mixture'), row.get('estimate'))
                    metrics.update(operation=row['operation'], sample_rate=row['sample_rate'])
                if 'reference_text' in row or 'hypothesis_text' in row:
                    if 'asr' not in context: raise ValueError('asr_revision_required')
                    metrics['wer'] = word_error_rate(row.get('reference_text'), row.get('hypothesis_text'))
                cases.append({'case_id':case, **metrics})
            result = {'status':'measured' if cases else 'incomplete', 'cases':cases}
        result['context'] = context
        experiments[name] = result
    canonical = json.dumps(evidence, sort_keys=True, separators=(',',':'), allow_nan=False).encode()
    return {'schema':REPORT_SCHEMA, 'evidence_sha256':hashlib.sha256(canonical).hexdigest(),
            'evidence_basis':'caller_supplied_measurements', 'experiments':experiments,
            'production_ready':False, 'runtime_readiness_changed':False}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError('duplicate_json_key')
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path, help='Local measurement JSON; never executable commands')
    args = parser.parse_args(argv)
    try:
        with args.evidence.open('rb') as stream: raw = stream.read(MAX_JSON_BYTES+1)
        if len(raw) > MAX_JSON_BYTES: raise ValueError('evidence_too_large')
        def invalid_constant(value): raise ValueError('nonfinite_json_number')
        evidence = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=invalid_constant)
        report = evaluate(evidence)
        print(json.dumps(report, indent=2, allow_nan=False))
        experiments = report['experiments'].values()
        if any(e.get('shortcut_check')=='fail' or e.get('robustness_check')=='fail' or e['status']=='failed' for e in experiments): return 4
        return 0 if all(e['status']=='measured' for e in experiments) else 3
    except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        print(json.dumps({'error':str(exc)[:240]}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
