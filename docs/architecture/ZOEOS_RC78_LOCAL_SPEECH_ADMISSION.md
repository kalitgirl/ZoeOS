# RC78 — local speech admission and model-cache recovery

The existing local speech route acquired its nonblocking busy lock only
after FFmpeg decoding, target isolation and speaker matching. Concurrent
requests could therefore duplicate expensive preprocessing. The same
route also retained the model and cache key after failed inference.
RC78 moves the existing lock to the entire local request path, with no
queue. Busy requests retain the existing local_whisper_busy error.
Configuration, audio and speaker rejection still preserve their existing
errors; the outer finally releases admission even on failure. Healthy
model reuse is preserved after preprocessing rejection. Failed model
loading, backend/path changes and inference errors clear both cached
references before another load. There is no automatic replay or cloud
fallback, and no new endpoint or dependency.

Executed the seven focused tests locally in a selected-source fixture
with real FFmpeg audio decoding, real NumPy PCM conversion and a
threaded barrier. The recognizer, configuration and speaker/isolation/
vocabulary dependencies were mocked; the local fixture uses minimal
dependency stubs, not the full application. All 7 passed in 1.131s.
Exact tested Git blobs:
- b1a5100beeec3aa95b454817703f1b5eb65b5e98
- 113268359cdd9d1015acf3f8ffc80934967fa443
Tests require FFmpeg and NumPy available. The original copied local
source matched 57d06e156459cb0d867ca5cfec95aad686e7644e.

This is process-local serial admission, not distributed coordination,
a hard inference timeout, guaranteed native memory release or model
asset immutability. No actual trained Whisper decoding was exercised;
the real runtime packages whisper and onnxruntime remain unavailable
in the local fixture environment. Full application and hosted CI
unverified. No new dependencies, paid services, activation or merge.
