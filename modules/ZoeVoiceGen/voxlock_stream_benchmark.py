"""Compare resident VoxLock batch and streaming output; research only."""
import argparse
import hashlib
import json
import math
import time

from .voxlock_candidate import FILES, MODEL, RATE, read_pcm
from .voxlock_streaming import StreamingIsolation, _audio, MAX_TOTAL

SCHEDULES = {'10ms': (160,), '40ms': (640,), 'irregular': (1,127,512,2048,16000)}
MAX_ERROR = .001
RMS_ERROR = .0001


def _digest(audio):
    return hashlib.sha256(audio.astype('<f4').tobytes()).hexdigest()


def compare(session, audio, enrollment):
    import numpy as np
    audio = _audio(audio, RATE, MAX_TOTAL)
    sample = _audio(enrollment, 5*RATE, 30*RATE)
    if not np.any(audio) or not np.any(sample):
        raise ValueError('silent_input_or_enrollment')
    # Dedicated research session only: compare with the same resident engine.
    with session._lock:
        if session._stream is not None:
            raise RuntimeError('stream_busy')
        start = time.perf_counter()
        batch = _audio(session._engine.isolate(audio.copy(), sample=sample.copy()), len(audio), len(audio))
        batch_seconds = time.perf_counter()-start
    runs = []
    for name, sizes in SCHEDULES.items():
        start = time.perf_counter()
        generation = session.begin(sample)
        enrollment_seconds = time.perf_counter()-start
        try:
            pos = emitted = pending = sequence = 0
            parts, boundaries, timings = [], [], []
            first = None
            overruns = 0
            while pos < len(audio):
                chunk = audio[pos:pos+sizes[sequence % len(sizes)]]
                t = time.perf_counter()
                out = session.push(generation, sequence, chunk)
                duration = time.perf_counter()-t
                timings.append(duration)
                overruns += duration > len(chunk)/RATE
                pos += len(chunk)
                if len(out):
                    if emitted:
                        boundaries.append(emitted)
                    emitted += len(out)
                    if first is None:
                        first = pos
                pending = max(pending, pos-emitted)
                parts.append(out)
                sequence += 1
            t = time.perf_counter()
            tail = session.finish(generation, sequence)
            flush_seconds = time.perf_counter()-t
            if len(tail) and emitted:
                boundaries.append(emitted)
            parts.append(tail)
            result = _audio(np.concatenate(parts), len(audio), len(audio))
        finally:
            session.cancel(generation)
        elapsed = time.perf_counter()-start
        error = result.astype(np.float64)-batch.astype(np.float64)
        peak = float(np.max(np.abs(error)))
        rms = float(np.sqrt(np.mean(error**2)))
        # Difference of sample-to-sample jumps relative to batch at output joins.
        join = max((abs(float(error[i]-error[i-1])) for i in boundaries), default=0.)
        timings.sort()
        runs.append({'schedule':name,'chunks':sequence,'samples':len(result),
                     'output_sha256':_digest(result),'peak_error':peak,'rms_error':rms,
                     'max_join_jump_error':join,'parity_met':peak<=MAX_ERROR and rms<=RMS_ERROR,
                     'max_pending_samples':pending,'first_output_input_samples':first,
                     'enrollment_seconds':enrollment_seconds,'flush_seconds':flush_seconds,
                     'p95_push_seconds':timings[math.ceil(.95*len(timings))-1],
                     'max_push_seconds':timings[-1],'push_budget_overruns':overruns,
                     'elapsed_seconds':elapsed,'real_time_factor':elapsed/(len(audio)/RATE)})
    return {'model':MODEL,'input_sha256':_digest(audio),'enrollment_sha256':_digest(sample),
            'batch_sha256':_digest(batch),'batch_seconds':batch_seconds,
            'batch_silent':not bool(np.any(batch)), 'runs':runs,
            'state':'parity_met_for_review' if all(r['parity_met'] for r in runs) else 'parity_not_met',
            'criteria':{'max_peak_error':MAX_ERROR,'max_rms_error':RMS_ERROR},
            'quality_measured':False,'live_latency_measured':False,'production_ready':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory');p.add_argument('mixture');p.add_argument('enrollment')
    p.add_argument('--enroll-sha256',required=True);p.add_argument('--chunk-sha256',required=True)
    a=p.parse_args(argv)
    try:
        hashes=(a.enroll_sha256,a.chunk_sha256)
        audio=read_pcm(a.mixture,1,30);sample=read_pcm(a.enrollment,5,30)
        start=time.perf_counter();session=StreamingIsolation(a.directory,hashes)
        load=time.perf_counter()-start
        report=compare(session,audio,sample)
        report.update(model_sha256=dict(zip(FILES,hashes)),model_load_seconds=load)
        print(json.dumps(report,indent=2,allow_nan=False))
        return 0 if report['state']=='parity_met_for_review' else 3
    except Exception:
        print(json.dumps({'state':'benchmark_failed','production_ready':False}))
        return 2


if __name__=='__main__':
    raise SystemExit(main())
