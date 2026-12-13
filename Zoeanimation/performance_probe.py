"""Opt-in synthetic square matrix multiplication benchmark for local Torch runtimes.

Run with python -m Zoeanimation.performance_probe --backend cpu. CUDA/ROCm
peak counters are device-wide within the process. Run in an idle process.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
from statistics import median
from time import perf_counter_ns

from .precision_probe import PRECISIONS

MAX_SIZE = 1024
MAX_WARMUP = 20
MAX_ITERATIONS = 100
MAX_WORK = 3 * 1024**3 * 30


def _p95(samples):
    ordered = sorted(samples)
    index = 0.95 * (len(ordered) - 1)
    low = math.floor(index)
    return ordered[low] + (ordered[math.ceil(index)] - ordered[low]) * (index - low)


def _measure(torch, device, dtype, inputs, reference, warmup, iterations):
    cuda = device.type == "cuda"
    mps = device.type == "mps"
    left, right = (tensor.to(device=device, dtype=dtype) for tensor in inputs)
    output = torch.empty_like(left)

    def synchronize():
        if cuda:
            torch.cuda.synchronize(device)
        elif mps:
            torch.mps.synchronize()

    for _ in range(warmup):
        torch.mm(left, right, out=output)
    synchronize()
    if cuda:
        torch.cuda.reset_peak_memory_stats(device)

    samples = []
    observed = None
    for _ in range(iterations):
        start = perf_counter_ns()
        torch.mm(left, right, out=output)
        synchronize()
        samples.append((perf_counter_ns() - start) / 1e6)
        if mps and hasattr(torch.mps, "current_allocated_memory"):
            current = torch.mps.current_allocated_memory()
            observed = current if observed is None else max(observed, current)
    peak = torch.cuda.max_memory_allocated(device) if cuda else None
    error = output.cpu().float() - reference
    if not torch.isfinite(error).all().item():
        raise ValueError("Nonfinite output or reference")
    return {
        "status": "measured", "median_ms": median(samples), "p95_ms": _p95(samples),
        "peak_gpu_allocated_bytes": peak, "max_sampled_gpu_allocated_bytes": observed,
        "max_absolute_error": error.abs().max().item(),
        "rmse": error.square().mean().sqrt().item(),
    }


def benchmark(backend="cpu", *, device_index=0, size=256, warmup=5, iterations=20):
    """Time one preallocated matrix product, comparing shared inputs to CPU FP32."""
    if backend not in ("cpu", "cuda", "rocm", "mps"):
        raise ValueError("Unknown backend")
    for name, value, minimum in (("device_index", device_index, 0), ("size", size, 1),
                                 ("warmup", warmup, 0), ("iterations", iterations, 1)):
        if type(value) is not int or value < minimum:
            raise ValueError(f"Invalid {name}")
    if size > MAX_SIZE or warmup > MAX_WARMUP or iterations > MAX_ITERATIONS:
        raise ValueError("Benchmark exceeds diagnostic limits")
    if 3 * size**3 * (warmup + iterations) > MAX_WORK:
        raise ValueError("Benchmark exceeds combined work limit")
    diagnostics = {"machine": platform.machine(), "os": platform.platform(),
                   "system_ram_peak_measured": False,
                   "model_inference_measured": False}
    report = {
        "scope": "synthetic_square_matmul", "backend": backend,
        "device_index": device_index if backend in ("cuda", "rocm") else None,
        "size": size, "warmup": warmup, "iterations": iterations, "seed": 67,
        "reference": "cpu_fp32", "diagnostics": diagnostics,
        "generation_ready": False, "state_modified": False,
        "results": {p: {"status": "not_tested"} for p in PRECISIONS},
    }
    try:
        import torch
        diagnostics["torch_version"] = str(torch.__version__)
        if backend in ("cuda", "rocm"):
            hip = getattr(torch.version, "hip", None)
            diagnostics.update(cuda_version=torch.version.cuda, hip_version=hip)
            if (("rocm" if hip else "cuda") != backend or not torch.cuda.is_available()
                    or device_index >= torch.cuda.device_count()):
                raise RuntimeError("Requested accelerator or device index unavailable")
            device = torch.device("cuda", device_index)
            props = torch.cuda.get_device_properties(device)
            diagnostics.update(device_name=props.name, total_memory_bytes=props.total_memory,
                               memory_method="torch_allocator_peak")
        elif backend == "mps":
            if not getattr(torch.backends, "mps", None) or not torch.backends.mps.is_available():
                raise RuntimeError("Metal Performance Shaders unavailable")
            device = torch.device("mps")
            diagnostics.update(macos_version=platform.mac_ver()[0],
                               memory_method="post_iteration_samples" if hasattr(
                                   torch.mps, "current_allocated_memory") else "unavailable")
        else:
            device = torch.device("cpu")
            diagnostics.update(threads=torch.get_num_threads(), memory_method="no_gpu")
        generator = torch.Generator(device="cpu").manual_seed(67)
        with torch.inference_mode(), torch.autocast("cpu", enabled=False), torch.autocast(device.type, enabled=False):
            inputs = [torch.randn(size, size, generator=generator, dtype=torch.float32,
                                  device="cpu") for _ in range(2)]
            reference = torch.mm(*inputs)
            for name, dtype in zip(PRECISIONS, (torch.float32, torch.float16, torch.bfloat16)):
                try:
                    report["results"][name] = _measure(torch, device, dtype, inputs, reference,
                                                       warmup, iterations)
                except (RuntimeError, ValueError, TypeError, NotImplementedError) as exc:
                    report["results"][name] = {"status": "error", "reason": str(exc)}
    except (ImportError, OSError, RuntimeError) as exc:
        diagnostics["error"] = str(exc)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("cpu", "cuda", "rocm", "mps"), default="cpu")
    parser.add_argument("--device-index", type=int, default=0)
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--iterations", type=int, default=20)
    report = benchmark(**vars(parser.parse_args()))
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if any(row["status"] == "measured" for row in report["results"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
