"""Explicit local CPU model smoke test; never downloads models."""
import argparse
import json
import math
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from zoeos_integration.memory_embeddings import LocalEmbeddings, cosine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    encoder = LocalEmbeddings(args.directory)
    load_seconds = time.perf_counter() - start
    samples = [
        ("I enjoy music", "I like listening to songs", "The weather is rainy"),
        ("I prefer tea", "Tea is my favourite drink", "Python compiles code"),
        ("Finish the character animation", "Complete the animated character", "The train is late"),
    ]
    rows = []
    timings = []
    for query, related, unrelated in samples:
        vectors = []
        for phrase in (query, related, unrelated):
            start = time.perf_counter()
            vector = encoder.encode(phrase)
            timings.append(time.perf_counter() - start)
            if len(vector) != 384 or not all(math.isfinite(v) for v in vector):
                raise RuntimeError("invalid_embedding")
            if not math.isclose(math.hypot(*vector), 1.0, abs_tol=1e-5):
                raise RuntimeError("invalid_norm")
            vectors.append(vector)
        positive = cosine(vectors[0], vectors[1])
        negative = cosine(vectors[0], vectors[2])
        rows.append({"related": positive, "unrelated": negative, "pass": positive > negative})
    passed = all(row["pass"] for row in rows)
    print(json.dumps({"load_seconds": load_seconds, "first_inference_seconds": timings[0],
                      "mean_subsequent_seconds": sum(timings[1:])/len(timings[1:]),
                      "cases": rows, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
