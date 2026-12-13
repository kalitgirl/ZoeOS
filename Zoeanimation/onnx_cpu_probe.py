"""Optional weight-free ONNX Runtime CPU diagnostic; not animation inference.

No model files, downloads, automatic installation or backend promotion.
The tiny standard ONNX protobuf graph is generated in memory, so the
optional onnx authoring package is not required.
"""
from __future__ import annotations

import argparse
import json
import platform
from statistics import median
from time import perf_counter_ns


def _varint(value):
    out = bytearray()
    while value >= 128:
        out.append((value & 127) | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def _int(field, value):
    return _varint(field * 8) + _varint(value)


def _bytes(field, data):
    return _varint(field * 8 + 2) + _varint(len(data)) + data


def _value(name, size):
    # ValueInfoProto -> TypeProto.tensor_type -> TensorShapeProto.
    shape = _bytes(1, _int(1, size)) * 2
    tensor = _int(1, 1) + _bytes(2, shape)  # FLOAT
    return _bytes(1, name) + _bytes(2, _bytes(1, tensor))


def _graph(size):
    node = _bytes(1, b"A") + _bytes(1, b"B") + _bytes(2, b"C") + _bytes(4, b"MatMul")
    graph = (_bytes(1, node) + _bytes(2, b"zoe_cpu_probe") +
             _bytes(11, _value(b"A", size)) + _bytes(11, _value(b"B", size)) +
             _bytes(12, _value(b"C", size)))
    return _int(1, 8) + _bytes(7, graph) + _bytes(8, _int(2, 13))


def benchmark(*, size=256, iterations=20, warmup=3, threads=2):
    if any(type(v) is not int for v in (size, iterations, warmup, threads)):
        raise ValueError("Integer diagnostic limits required")
    if not (1 <= size <= 1024 and 1 <= iterations <= 50 and
            0 <= warmup <= 10 and 1 <= threads <= 8):
        raise ValueError("Diagnostic limits exceeded")
    if size**3 * (iterations + warmup) > 24 * 1024**3:
        raise ValueError("Combined diagnostic work limit exceeded")
    report = {
        "scope": "synthetic_onnx_cpu_matmul_only", "machine": platform.machine(),
        "provider": "CPUExecutionProvider", "precision": "fp32",
        "size": size, "threads": threads, "iterations": iterations, "warmup": warmup,
        "seed": 67, "status": "needs_setup", "generation_ready": False,
        "animation_model_inference_measured": False, "state_modified": False,
    }
    try:
        import numpy as np
        import onnxruntime as ort
    except ImportError as exc:
        report["reason"] = str(exc)
        return report
    report["runtime_version"] = ort.__version__
    report["available_providers"] = ort.get_available_providers()
    try:
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(_graph(size), sess_options=options,
                                       providers=["CPUExecutionProvider"])
        if session.get_providers() != ["CPUExecutionProvider"]:
            raise ValueError("Unexpected execution provider")
        rng = np.random.default_rng(67)
        a = rng.standard_normal((size, size)).astype(np.float32)
        b = rng.standard_normal((size, size)).astype(np.float32)
        reference = a.astype(np.float64) @ b.astype(np.float64)
        inputs = {"A": a, "B": b}
        for _ in range(warmup):
            session.run(["C"], inputs)
        samples = []
        for _ in range(iterations):
            start = perf_counter_ns()
            output = session.run(["C"], inputs)[0]
            samples.append((perf_counter_ns() - start) / 1e6)
        error = output.astype(np.float64) - reference
        if output.dtype != np.float32 or output.shape != (size, size) or not np.isfinite(error).all():
            raise ValueError("Unexpected or nonfinite output")
        if not np.allclose(output, reference, rtol=1e-4, atol=2e-4):
            raise ValueError("Output failed independent float64 reference")
        report.update(status="measured", median_ms=median(samples),
                      max_ms=max(samples), max_absolute_error=float(np.max(np.abs(error))),
                      rmse=float(np.sqrt(np.mean(error**2))))
    except Exception as exc:
        report.update(status="error", reason=str(exc))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--iterations", type=int, default=20)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--threads", type=int, default=2)
    report = benchmark(**vars(parser.parse_args()))
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0 if report["status"] == "measured" else 1


if __name__ == "__main__":
    raise SystemExit(main())
