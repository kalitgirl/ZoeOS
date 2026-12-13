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
