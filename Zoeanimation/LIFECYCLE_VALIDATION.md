# ZAS-LTX-125 — Animation lifecycle validation

## Scope and evidence

The new regression `PublishedVideoTests.test_published_animation_lifecycle_across_restart` uses the existing guarded worker subprocess fixture. It is a synthetic worker, not model inference. The regression covers journal publication, searchable recorded completion, verified copy acquisition, persistent preview publication, reopening the queue, preview restoration, export integrity, no-clobber refusal, wrong-digest refusal, explicit stopped-viewer recovery and preservation of source/copy/preview.

Run from repository root:

```sh
python -m unittest Zoeanimation.tests.test_output_history.PublishedVideoTests.test_published_animation_lifecycle_across_restart -v
python -m unittest Zoeanimation.tests.test_output_history Zoeanimation.tests.test_native_preview_cache -v
python -m Zoeanimation.benchmark_media_verification
```

The integration regression is committed but not executed in this environment: the full repository checkout was unavailable (GitHub DNS resolution failed). Do not interpret a successful commit, mergeability or source inspection as a passing integration test.

### Independently executed media smoke check

A Linux sandbox generated a two-second H.264 MP4 with FFmpeg (160 × 96, 24 fps, 48 frames, 30,910 bytes) and extracted a JPEG frame (4,500 bytes). The unchanged production verifier was executed from a local copy whose Git blob SHA-1 matched `f4a087d744337d3bbf6bfebf79a90120eebd2f4c`.

- Original verified: pass.
- Exact byte copy verified: pass.
- One-byte, same-length modification rejected: pass.
- Original bytes preserved: pass.

This is not execution of the full library lifecycle, actual model generation, native AVFoundation decoding or the production export path.

## Release gates (all require recorded evidence)

| Gate | Required evidence |
| --- | --- |
| Python integration | Full relevant suite on the exact candidate commit; no skipped mandatory tests |
| Native compilation | Successful macOS Xcode build of the same candidate |
| Native library | Actual generated or locally approved fixture MP4: search, metadata, playback, thumbnail, restart restoration |
| Cancellation | Stop while loading; decoder task joins before lease release; no stale frame publication |
| Pressure | Inject or observe normal/warning/critical transitions; retain active playback and lease |
| Interrupted operations | Lost release response and catalogue removal response; exact status reconciliation |
| Save As | Native dialogue, unused destination, identical SHA-256, no-clobber and wrong-digest refusal |
| Trusted recovery | Explicit stopped-viewer confirmation, stale inventory refusal, no source deletion |
| Real model | Separately approved compatible model/runtime, actual inference and output verification |

No generation readiness or merge approval is inferred. Do not download models or use paid services for the synthetic regression. Do not automatically remove video files or release abandoned viewer leases.


## ZAS-LTX-126 — Mac execution recovery (13 December 2026)

Candidate tested: `270ea9d6fff1cf233ad94745ba66baa41a5f3b14` (detached temporary Git worktree, not the user's main working tree).

- Fetch of the exact candidate on the connected Mac: exit 0.
- Xcode scheme discovery: exit 0, scheme ZoeOS.
- Python 3.13.7: `python3 -m unittest Zoeanimation.tests.test_output_history Zoeanimation.tests.test_native_preview_cache -v`: 17 tests in 10.963 seconds, 15 passed, 2 setup errors, exit 1.
- All 12 OutputHistoryTests and all 3 NativePreviewCacheTests passed. Both PublishedVideoTests failed in fixture setup because the executable `ffmpeg` was unavailable. No guarded publication or integrated lifecycle result can be inferred from those errors.
- Full unsigned Debug Xcode build of the exact candidate: **BUILD SUCCEEDED**, exit 0, 46.78 seconds (separate derived-data directory, CODE_SIGNING_ALLOWED=NO). This establishes compilation, not runtime playback or a signed release.
- Hosted Actions for the candidate: seven completed runs, all failed. Animation dependency preflight job log retrieval returned HTTP 404 BlobNotFound; cause not established.

No dependency installation, model load, merge, or modification of the user's main checkout was required. Native playback, decoded thumbnail and Save As UI tests remain outstanding. The passing Swift cache/lifecycle tests exercise platform-neutral helpers, not live AVFoundation or system memory-pressure events.
