"""Opt-in synthetic benchmark for the actual production artifact verifier.

Run from the repository root: python -m Zoeanimation.benchmark_media_verification
No models, existing videos or persistent caches are accessed.
"""
import argparse
import hashlib
import json
import platform
from pathlib import Path
import statistics
import tempfile
from time import perf_counter

from .worker_publication import verify_staged_artifact


def benchmark(sizes=(16, 64, 256), repeats=3):
    sizes = tuple(sizes)
    if (not sizes or len(sizes) > 8 or any(type(n) is not int or not 1 <= n <= 512 for n in sizes)
            or type(repeats) is not int or not 1 <= repeats <= 10):
        raise ValueError("Benchmark limits exceeded")
    block = bytes(range(256)) * 4096
    results = []
    with tempfile.TemporaryDirectory(prefix="zoe-media-benchmark-") as directory:
        path = Path(directory) / "synthetic.mp4"
        for size in sizes:
            digest = hashlib.sha256()
            with path.open("wb") as stream:
                for _ in range(size):
                    stream.write(block)
                    digest.update(block)
            telemetry = dict(scope="executor_wall_time_and_artifact", generation_ready=False,
                             artifact_sha256=digest.hexdigest(), artifact_bytes=size*1024**2)
            samples = []
            for _ in range(repeats):
                start = perf_counter()
                verify_staged_artifact(path, telemetry)
                samples.append(perf_counter()-start)
            median = statistics.median(samples)
            results.append(dict(size_mib=size, samples_seconds=samples, median_seconds=median,
                                median_mib_per_second=size/median))
    return dict(scope="synthetic_artifact_verification_benchmark", platform=platform.platform(),
                repeats=repeats, results=results, video_decode_measured=False,
                cold_cache_controlled=False, generation_ready=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[16, 64, 256])
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.sizes, args.repeats), indent=2))
