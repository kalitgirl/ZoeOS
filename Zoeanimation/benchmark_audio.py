"""Synthetic frame processing benchmark; no microphone, model or network access."""
import argparse
import json
import math
import platform
import random
import statistics
import struct
import time
from .adapters.ltx2.conversation_audio import ConversationAudio


def benchmark(frames=1000):
    if type(frames) is not int or not 100 <= frames <= 10000:
        raise ValueError('Expected 100–10000 frames')
    import numpy as np
    rng = random.Random(42)
    inputs = []
    for _ in range(100):
        samples = [rng.randrange(-12000, 12000, 2) for _ in range(320)]
        ref = struct.pack('<320h', *samples)
        mic = struct.pack('<320h', *(v//2 for v in samples))
        mixed = struct.pack('<320h', *(v//2 + rng.randint(-2000, 2000) for v in samples))
        inputs.append((ref, mic, mixed))
    results = {}
    for mode in ('passthrough', 'echo_adaptation', 'double_talk'):
        engine = ConversationAudio()
        def process(i):
            ref, mic, mixed = inputs[i % len(inputs)]
            if mode == 'passthrough':
                return engine.process(mic)
            if mode == 'echo_adaptation':
                return engine.process(mic, playback_reference=ref, alignment_verified=True, correlation=1.)
            return engine.process(mixed, playback_reference=ref, alignment_verified=True,
                                  correlation=.8, user_activity_confirmed=True)
        for i in range(100):
            process(i)
        times = []
        for i in range(frames):
            start = time.perf_counter_ns()
            process(i)
            times.append((time.perf_counter_ns()-start)/1e6)
        mean = statistics.mean(times)
        results[mode] = {'mean_ms': mean, 'p95_ms': sorted(times)[math.ceil(.95*frames)-1],
                         'max_ms': max(times), 'over_20ms': sum(t>20 for t in times),
                         'realtime_factor': mean/20}
    return {'schema_version': 1, 'platform': platform.platform(), 'python': platform.python_version(),
            'numpy': np.__version__, 'frames_per_mode': frames, 'frame_ms': 20, 'results': results}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frames', type=int, default=1000)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.frames), indent=2))
