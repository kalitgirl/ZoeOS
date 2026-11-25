# RC49 — persistent research-only VoxLock streaming

StreamingIsolation uses the RC46 local model integrity checks and the
inspected VoxLock 1.3.1 stream(sample), push(audio, frames_per_run=16),
and flush() API (upstream core.py blob
d6f1e99a9d3e2f0d5804b714e230966df9d93952). It retains one model
instance (CPU providers only, one thread) and creates a fresh explicitly
enrolled stream for each turn. It does not invoke automatic enrolment
or live() pass-through. Use reviewed, immutable model assets and runtime.

Research API:
    session = StreamingIsolation(model_directory, (enroll_sha, chunk_sha))
    generation = session.begin(enrollment_float32)
    output = session.push(generation, 0, first_chunk_float32)
    # Increment sequence for each subsequent push.
    tail = session.finish(generation, next_sequence)
    # Or session.cancel(generation) to discard the active state.

16 kHz mono normalized float arrays only; enrollment 5–30 seconds,
chunks 1–16000 samples, total 1–30 seconds on successful finish.
At most 4096 samples of outstanding output (an engineering bound,
not measured latency); exact final sample accounting required.
Generation and sequence checks reject stale, duplicate and out-of-order
operations without advancing the active stream. Invalid current audio,
failed inference or output contract violation discards the stream.
A new turn creates a fresh upstream stream, not flush-and-reuse of old
recurrent state. Model sessions persist in the StreamingIsolation instance.
No new network, web endpoint, auto-activation or authentication.

Returned chunks are provisional: a caller must discard them on failed
finish or cancellation and not submit them as a completed transcript.
Calls are synchronous and serialized by a lock; cancellation does not
preempt in-flight ONNX work, and no hard execution timeout is imposed
inside the process. No guaranteed secure erasure of model/voice memory.
This interface is not yet connected to browser or local live ASR.

## Executed verification

Fresh selected fixture /mnt/data/zoe_rc49 copied from RC48, with
the RC46 verification/WAV helpers and constants. Ran:
    python -m unittest discover -s tests -v

20 tests passed (0.277 seconds): ten existing RC48 tests and ten new
streaming tests. The new tests use NumPy and a simulated engine with
a 384-sample holdback and deterministic half-amplitude transform,
not actual recurrent ONNX execution. Covers uneven chunk continuity,
exact flush, model reuse with separate stream state, stale generation,
duplicate/out-of-order sequence, non-silent enrollment, busy state,
invalid current input/output, pending/duration bounds and model
integrity/provider checks. Exact committed and tested blobs:
- voxlock_streaming.py: 6ac4b357df1deaab4ad06c2dddc99d401b5280b0
- test_voxlock_streaming.py: f8b0d1130b56c20a6b9a97d0e4d5fae6e5d51872

NumPy and huggingface_hub are available; voxlock, onnxruntime and onnx
remain absent. No genuine model weights were provisioned. No actual
neural-state validation, latency, isolation quality, browser/hardware
or full-repository test run. No paid compute, dependencies installed,
merge or production readiness change. Next: measure streaming vs batch
parity and actual CPU processing latency on a trusted connected host
with provisioned model assets, before connecting live ASR.
