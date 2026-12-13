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


## ZAS-LTX-127 — FFmpeg recovery and native media smoke (13 December 2026)

- Downloaded FFmpeg and FFprobe 9.1-tessus Intel macOS ZIPs from the third-party provider linked by ffmpeg.org. Resumed interrupted transfer and checked both ZIP archives. SHA-256: ffmpeg ZIP `9962f7b3c01af9ac89673c91df9ef998343a280ac0857c295e2d2a301820598a`; ffprobe ZIP `fe81b028c213d6387a5c6b315692b3ceddcd31eb6dae55bbcae257a862573918`.
- Both detached OpenPGP signatures verified against the provider's published fingerprint `20F6EA3E0CFD6B4C53447A73476C4B611A660874` using PGPy 0.6.0 in a temporary Python environment. PGPy warns that revocation, self-signature and key flag checks are not implemented. The FFmpeg executable was not Apple-code-signed. No Gatekeeper settings or quarantine attributes were changed.
- Both programs returned version 9.1-tessus on the connected x86_64 Mac. Added their temporary directory to PATH for the test invocation only.
- Repeated `python3 -m unittest Zoeanimation.tests.test_output_history Zoeanimation.tests.test_native_preview_cache -v` on the same code candidate `270ea9d6fff1cf233ad94745ba66baa41a5f3b14` (subsequent changes before this entry were documentation only): **17/17 passed**, no errors or skips, 7.155 seconds, exit 0. Both previously blocked publication tests passed, including guarded synthetic worker publication, library search, thumbnail catalogue restoration, export hash/size/no-clobber checks and explicit abandoned lease recovery.

### Independent native AVFoundation smoke

Compiled and executed a standalone Swift program on the connected Intel Mac. It created a 64 × 64, 24 fps H.264 MP4 using AVAssetWriter, with 48 synthetic frames. All eight assertions passed: writer completion, two-second duration, track dimensions, nominal 24 fps, AVAssetImageGenerator thumbnail, bounded JPEG (1,467 bytes), ImageIO decoding, and AVPlayer media clock advancing to 0.259430278 seconds before pause and item removal. Exit 0, process runtime 6.01 seconds including compilation.

This is actual native framework execution, **not** a full interactive ZoeOS panel test. The real model, in-app playback/thumbnail UI, Save As dialogue, live memory-pressure/cancellation integration, signed release and hosted workflow recovery are still unverified. No model weights, paid services, system-wide package installation or merges were used. Temporary worktree and test tools remain available locally.


## ZAS-LTX-128/129 — Native client lifecycle and export correction (13 December 2026)

The native lifecycle smoke test initially passed five checkpoints but rejected the export receipt. Diagnostic instrumentation in the detached test worktree confirmed that the digest, byte count, scope, job ID and safety flags matched; only the path spelling differed. Foundation shortened the existing destination parent from `/private/var/...` to `/var/...`, while Python's POSIX path resolution retained the canonical spelling. The temporary instrumentation was removed before retesting.

The production Swift export client now uses POSIX `realpath` for the existing parent only, preserving the final filename and exact receipt comparison. The Python exporter retains its existing no-clobber, source-digest, destination and approval checks. The native test runner no longer accidentally discovers imported fixture test classes, and reports subprocess stderr on failure.

Candidate tested: `25775491cf24ed0e713fc213548e6c936fcdba20` on the connected Intel Mac, using the isolated FFmpeg tools and detached worktree.

```sh
python3 -m unittest Zoeanimation.tests.test_native_media_lifecycle Zoeanimation.tests.test_output_history Zoeanimation.tests.test_native_preview_cache -v
```

**18/18 tests passed**, no errors or skips, 16.736 seconds, exit 0. The native Swift executable passed all eight checkpoints: searchable library; native JPEG creation and persistence; AVPlayer media clock; exact lease release reconciliation; JPEG restoration and ImageIO decoding; native export bridge and byte equality; no overwrite; final lease inventory empty.

These tests exercise real Swift client code, native media frameworks, authenticated loopback HTTP, SQLite, and the Python export subprocess. They do not drive the interactive SwiftUI view or NSSavePanel. A full Xcode build was established for the earlier candidate; a fresh full build of this correction is not yet recorded. Real model inference, system memory-pressure integration, interactive cancellation, signed distribution and hosted Actions remain open release gates.


## ZAS-LTX-130 — Save As session hardening and expanded Mac validation (13 December 2026)

The Save As action now reserves the busy session before entering AppKit's modal event loop. After approval, it checks the exact selected lease, panel presentation epoch, visibility, release certainty and cancellation state before invoking the export subprocess. A panel disappearing and returning invalidates its previous approval. This does not change the exporter or grant automatic file replacement.

Candidate tested: `4263d65abb911046d1463aa88d1617f38401c688` on the connected Intel Mac in the detached worktree.

- Unsigned Debug Xcode build (CODE_SIGNING_ALLOWED=NO): **BUILD SUCCEEDED**, exit 0, 27.75 seconds. The preceding export correction also built successfully in 12.38 seconds.
- Expanded six-module regression suite: **34/34 passed**, no skips or errors, 25.103 seconds, exit 0.
- Native media client: all eight checkpoints passed again.
- New platform-neutral modal session helper: seven assertions passed for valid, absent, changed, stale, hidden, uncertain and cancelled session states.
- Reviewed synthetic worker integration: all four tests passed, including active loading cancellation, stage trace and retry after partial failure.

```sh
python3 -m unittest Zoeanimation.tests.test_native_media_lifecycle Zoeanimation.tests.test_output_history Zoeanimation.tests.test_native_preview_cache Zoeanimation.tests.test_control_http Zoeanimation.tests.test_generation_claim Zoeanimation.tests.test_reviewed_worker_integration -v
```

Interactive automation remains blocked: the remote Swift process reported `AXIsProcessTrusted() == false`. No accessibility permissions or security settings were changed. The real NSSavePanel interaction, visible playback panel, native memory-pressure notifications and interactive decoder cancellation remain unverified. The seven hosted workflows at the preceding candidate `6dcfb588ef80cfae8cb1ac5eb59d07647bb76da3` failed; macOS shell, dependency preflight and runtime smoke job logs returned 404 BlobNotFound, with empty step lists. No CI root cause is established. No real model inference, signed distribution or merge approval is inferred.


## ZAS-LTX-131 — Entire animation subsystem regression (13 December 2026)

Candidate `a892da85ec12c6851bd4e03044fcad99095d3736`, connected Intel macOS host, Python 3.13.7, FFmpeg/FFprobe 9.1-tessus, declared preflight dependency packaging 26.4 in the isolated verifier environment.

The initial full 71-module run on `a91d94b608099b93a604c1acff3b6672ca68db4e` ran 450 tests in 66.681 seconds with 39 failure reports (including subtest failures) and 2 skips. The installed system Python lacked the declared diagnostic packaging dependency, causing 36 preflight failure reports. Two installer location assertions compared unresolved macOS temporary paths with canonical paths; the test fixture now resolves its root. A real Python 3.13 compatibility defect allowed a looping model directory to be reported as missing rather than blocked because non-strict pathlib resolution changed. The model profile inspector now uses strict resolution, preserves legitimate missing-directory setup results, and rejects ELOOP/legacy symlink-loop exceptions. No change to model approval policy or actual installation was made.

Targeted re-run of the affected three modules: **65/65 passed** in 0.901 seconds.

Full corrected run: **450 tests, 448 passed, 2 skipped, zero failures or errors**, 65.063 seconds, exit 0. Both skips were the optional actual PyTorch CPU performance/precision probes (PyTorch absent). All eight native client checkpoints passed. The separate animation router contract smoke emitted 20 passing checks and exit 0.

Python 3.13 filesystem discovery with an explicit top-level directory failed because the test folder is a namespace package. The actual run explicitly enumerated all 71 test modules:

```python
import unittest
from pathlib import Path
modules = ['Zoeanimation.tests.' + p.stem
           for p in sorted(Path('Zoeanimation/tests').glob('test_*.py'))]
result = unittest.TextTestRunner(verbosity=2).run(
    unittest.defaultTestLoader.loadTestsFromNames(modules))
raise SystemExit(not result.wasSuccessful())
```

Environment: temporary FFmpeg and preflight virtual-environment executables on PATH, HF_HUB_OFFLINE=1 and TRANSFORMERS_OFFLINE=1. No model weights downloaded. Logs retained in the isolated host test environment. The most recent seven hosted Actions runs reported failure; root cause is still not established. The successful unsigned Xcode build in ZAS-LTX-130 remains the latest native compilation evidence; this phase changed Python and tests only.

### Interactive acceptance checklist — still open

Use an isolated private test queue with a verified synthetic MP4 and the candidate app, never the user's live queue. Mark each item only with observed evidence.

- [ ] Open Animation Monitor and Generation history, locate the fixture by search, and confirm the actual thumbnail and decoded duration, resolution and frame rate.
- [ ] Play/pause, stop and release; confirm exact lease absent; reopen and verify persisted thumbnail restoration.
- [ ] Open Save As, cancel without export, then approve a new destination. Verify identical bytes and SHA-256; reject an existing destination without modification. Close/reopen the panel during approval and confirm stale approval is refused.
- [ ] Cancel thumbnail loading and stop playback during active decoding; verify no stale preview publication and lease release only after task completion.
- [ ] Exercise actual normal/warning/critical memory-pressure notifications, confirm preview limits and active playback protection, then explicitly retry after recovery.
- [ ] Simulate interrupted release and catalogue response using the isolated transport; inspect actual retained/absent state.
- [ ] Complete signed distribution and separately approved real-model inference checks before declaring release-ready.

Accessibility authorisation has not been granted to the remote automation process; no security permission changes were made. Local test success does not clear hosted CI, interactive UI, actual PyTorch performance, real model inference or signed distribution gates.


## ZAS-LTX-132 — Actual Intel Mac hardware and ONNX CPU diagnostics (13 December 2026)

Connected Mac reported x86_64, MacBookPro16,1, Intel Core i9-9980HK at 2.40 GHz, eight physical cores, sixteen logical CPUs, AVX2/FMA, 34,359,738,368 bytes installed RAM, Intel UHD 630 and AMD Radeon Pro 5500M (reported 8 GB VRAM, Metal 3). GPU free memory and compute-runtime compatibility were not measured. Optional psutil 7.2.2 installed in the isolated test environment enabled the existing host inventory to observe 13,840,068,608 bytes available RAM and 1,332,016,730,112 bytes free on the selected storage volume at benchmark start. Neither observation is a reservation.

Binary-only package resolver on Python 3.13.7 found no compatible torch>=2.7,<3 distribution in the configured index. This is a specific interpreter/platform/package-range observation, not proof that every PyTorch build or source build is unavailable. ONNX Runtime 1.23.2 and NumPy 2.5.5 installed successfully in the isolated virtual environment; CPU, CoreML and Azure providers were listed. Only CPU was executed, with an explicit CPU-only provider configuration and no network inference.

New optional `Zoeanimation.onnx_cpu_probe` constructs a standard single-node FP32 MatMul ONNX graph in memory with no weights or model download. It checks output shape, dtype, finite numerical error and agreement with a float64 reference. It does not modify the animation router, approve a model, or imply generation readiness.

Actual median milliseconds from the Mac (15 timed runs and three warmups per configuration):

| Matrix dimension | 1 thread | 2 threads | 4 threads | 8 threads |
|---|---:|---:|---:|---:|
| 256 | 0.748916 | 0.352379 | 0.272443 | 0.172429 |
| 512 | 5.569883 | 2.324564 | 1.911311 | 1.156531 |
| 1024 | 37.469835 | 21.431203 | 9.917102 | 11.037022 |

All 12 configurations completed, with 180 timed calls and final-output numerical validation for each configuration. Largest observed absolute error 0.00004444204463727175; largest RMSE 0.000006751039486721999. The 1024 case favoured four threads in this short experiment; this does not establish a production threading default or video FPS. No end-to-end model latency, peak model memory, FP16/BF16, CoreML execution or GPU acceleration claim is made.

After correcting the missing-dependency test's module-import fixture (restoring all sys.modules could unload NumPy's native extension), all 19 targeted tests passed in 0.264 seconds on candidate `bb801d0ad940b4768b44efe950df8600278fecc6`, including four new ONNX probe tests, host inventory and resource budgets. Previous full 450-test suite was not repeated in this phase.

```sh
python -m Zoeanimation.onnx_cpu_probe --size 1024 --threads 4 --iterations 15 --warmup 3
python -m unittest Zoeanimation.tests.test_onnx_cpu_probe Zoeanimation.tests.test_host_inventory Zoeanimation.tests.test_resource_budget -v
```

Real animation inference remains gated on a compatible, explicitly reviewed runtime and exact model revision, licence, operator/precision support, validated model-specific memory budget, and actual end-to-end output evidence. ONNX is only a research candidate, not a replacement for the existing PyTorch/Diffusers animation executor. No model-specific licence was reapproved or changed. Interactive acceptance and hosted CI remain open.


## ZAS-LTX-133 — CoreML assignment and discrete AMD Metal computation

On the connected Intel Mac, Metal enumerated the Intel UHD 630 and AMD Radeon Pro 5500M. The Radeon reported a recommended maximum working set of 8,573,157,376 bytes, not a measurement of free VRAM or a reservation.

The new CoreML diagnostic explicitly requests CPUOnly or CPUAndGPU with the NeuralNetwork model format and records actual ONNX Runtime node profiling. For the 256-square dynamic-input FP32 MatMul, both configurations executed on CPUExecutionProvider. Registration of CoreMLExecutionProvider did not establish GPU execution. The diagnostic never promotes a model or claims GPU execution from provider assignment alone.

Separately, the new native Swift smoke compiled with `swiftc -O -parse-as-library macOS/ZoeOS/Tests/MetalComputeSmoke.swift -o /tmp/zoe-metal-smoke-133` and executed on the Radeon Pro 5500M using explicit MetalPerformanceShaders matrix multiplication, managed buffers and synchronized CPU readback. It completed 45 timed calls (15 per size after three warmups) with all 1,376,256 elements of the final outputs matching independent Float64 references exactly. Exit 0; 11.77 seconds including compilation and reference checking.

| Square matrix dimension | Median wall ms | Maximum wall ms | Three buffer bytes | Final verified elements |
| --- | ---: | ---: | ---: | ---: |
| 256 | 0.433350 | 0.468098 | 786432 | 65536 |
| 512 | 1.433441 | 1.538301 | 3145728 | 262144 |
| 1024 | 1.619500 | 2.822712 | 12582912 | 1048576 |

Timing includes encoding, submission, synchronization, completion and output readback, not just kernel execution. Inputs differ from the earlier ONNX CPU probe, and there is no controlled same-input speedup comparison. The exact reference uses bounded binary fractions, so zero error is not evidence of arbitrary model numerical equivalence. Buffer bytes exclude driver allocations and other runtime overhead. No sustained memory, thermal or end-to-end animation benchmark has been performed.

Candidate `b68fda1b9b90aff16b5b1e4ca3c4e897cc52826f`: seven targeted ONNX and CoreML tests passed in 0.194 seconds on the Mac. The earlier full animation regression suite was not repeated here. Native MPS matrix execution is demonstrated, but no PyTorch MPS/ROCm support, ONNX GPU execution, model operator compatibility, licence approval or real generation readiness follows from it. No model downloads, system-wide installs or routing changes. Hosted CI and interactive application acceptance remain unresolved.
