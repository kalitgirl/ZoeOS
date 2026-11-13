# Wan-Animate-2 optional adapter foundation

Zoe Animation Studio is beginning an adapter for the official [Wan-Video/Wan-Animate-2](https://github.com/Wan-Video/Wan-Animate-2) model family. This is an integration specification and policy registration, **not yet an executable renderer**.

## Intended Zoe workflow

- Reference input: the canonical Zoe character image, with framing and identity settings held stable.
- Motion input: a user-selected driving video.
- Prompt input: a local prompt describing Zoe's look and desired camera viewpoint.
- Output: a locally generated video artifact with provenance, validated frame count, dimensions, codec/container, and playback/download handling.
- Default preset: distilled checkpoint for fewer denoising steps; base checkpoint is a quality option.
- Fallback: keep the existing Wan2.2-Animate-14B character-animation/replacement workflow independently selectable. Never silently swap the selected model.

## Official integration facts

- Upstream source: https://github.com/Wan-Video/Wan-Animate-2
- Official model: https://huggingface.co/Wan-AI/Wan2.2-Animate-2-14B
- Diffusers guide: https://huggingface.co/docs/diffusers/main/en/api/pipelines/wan_animate_2
- ComfyUI official template: https://github.com/Comfy-Org/workflow_templates/blob/main/templates/video_wan_animate2.json
- Diffusers 0.40.0 introduced this model as **Modular Diffusers blocks**, not a conventional `DiffusionPipeline`. Use the current ModularPipeline interface documented upstream; do not assume a `WanAnimate2Pipeline` class.
- Upstream Python install instructions currently specify Python 3.11 and Torch 2.7.0 / torchvision 0.22.0 / torchaudio 2.7.0, plus flash-attn. Treat these as upstream installation inputs, not proof that they suit every local CUDA build.
- Base generation uses classifier-free guidance; distilled generation uses few steps and its guider fixes guidance_scale to 1.0. Do not pass a removed/unsupported guidance argument.
- The official ComfyUI workflow describes the WanAnimate2ToVideo conditioning node and optional WanAnimate2Cache. Pose-cache use trades system RAM for lower latency. Model/precision assets vary by workflow.

## License / territory gate

The upstream repository and official Wan-AI model card declare Apache-2.0. No UK territorial exclusion was identified in the reviewed official terms. This adapter is recorded as allowed for Zoe's private, local personal use in the UK.

Keep upstream code and weights external, downloaded by explicit user action or an owner-controlled local setup flow. Do not redistribute them inside Zoe. Recheck before distribution, public release, paid use, SaaS use or ZoeOS distribution. Model license statements are not a legal opinion.

HunyuanVideo remains excluded for UK territory; Wav2Lip remains excluded under Zoe's project policy. This adapter must not alter either exclusion.

## Implementation milestones

1. **Registry/policy (current):** source URL, personal-use/UK flags, license recheck triggers and Diffusers security pin recorded.
2. **Adapter contract:** typed request for reference image, driving-video path, prompt, output settings and model preset; validated paths and explicit selected adapter.
3. **Dependency preflight:** Python/Torch/CUDA/attention backend, Diffusers version, checkpoint presence, component pairing, device memory and precision capability; report setup/validation states without claiming readiness.
4. **Executor:** isolated environment, official modular pipeline loading, safe model cache paths, cancellation, bounded logs and cleanup.
5. **Artifact validation:** actual video decode, frame/duration checks, metadata/provenance and failure handling.
6. **Regression tests:** offline policy/contract tests, mocked pipeline contract tests, and hardware-specific smoke render. No GPU test is represented as passed until performed locally.
7. **Studio autonomy:** local asset library, animation timeline, keyframe/clip assembly, retiming, compositing, rendering queue, project save/reopen and local prompt/character tools.

## Progress: dependency preflight profile added

`config/preflight_profiles.json` now contains a read-only profile for the pinned Diffusers version and upstream Python/Torch stack. Offline tests cover expected dependency metadata and missing-package setup reporting. This checks distribution versions only; it does not confirm CUDA build, drivers, GPU memory, flash-attn, checkpoint component pairing or pipeline execution.

## Progress: typed request and review-only plan

`request.py` validates explicit local reference-image and driving-video paths, accepted file extensions, prompt, base/distilled preset, frame convention, dimensions, FPS and inference-step bounds. `prepare_request()` returns a reviewable plan with official model IDs and preset sampling defaults. It is deliberately non-executable: it does not import Torch/Diffusers, download weights, or modify files. `test_request.py` provides offline contract tests with temporary fixture files; tests have been authored but are not claimed as executed in this GitHub-only workflow.

## Progress: gated local executor scaffold

`executor.py` defines an explicit `execute_plan()` boundary. Model loading requires `confirm_model_load=True`, accepts only the registered base/distilled model IDs, imports heavy dependencies lazily, and forces `local_files_only=True` for model/component loading. It uses the documented ModularPipeline interface and writes a local video artifact. The executor now requires an ffprobe decode/count pass before returning success: exactly one video stream, expected dimensions and FPS, a compatible container/codec, the exact requested segment frame count, and consistent duration. A missing ffprobe binary fails closed. It is not registered in the router and is not yet validated against the target checkpoint, a live Diffusers environment, or GPU memory. Offline tests mock ffprobe, and CPU integration tests generate a small real FFmpeg MP4 and verify decoded frames and corrupt-file rejection. Only a real GPU render can establish end-to-end generation readiness. Treat it as an execution scaffold, not as a tested renderer.

## Readiness

The registry, preflight profile, typed request, review-only planner, gated executor scaffold, and decode-based artifact validation are in place. They do not install packages or automatically download model files, and they do not verify local GPU capacity or enable generation through ZoeOS routing. Do not report this adapter as installed or generation-ready until dependency checks, CI contract tests, actual local GPU rendering, and real video artifact decoding pass.

## Controlled 81-frame GPU smoke command (opt-in)

From the repository root, with an owner-provided canonical Zoe image, driving
motion video, local model weights, a compatible CUDA host, and the pinned
runtime already installed:

```sh
python -m Zoeanimation.wan_animate_2_smoke \
  --reference-image /absolute/path/zoe.png \
  --driving-video /absolute/path/motion.mp4 \
  --output /absolute/path/zoe-smoke.mp4
```

This is a **dry run**. It checks the request and reports the intended 640x800,
24 FPS, 81-frame output without loading Torch, a checkpoint or writing video.
Only on a verified compatible CUDA host, explicitly opt in to a real render
by adding `--execute --confirm-model-load`. The executor uses cached weights
only and fails closed when CUDA or dependencies are unavailable. Successful
generation requires the exact 81 decoded frames and a playable MP4. This
does not test visual likeness, eye tracking or motion quality: those still
require human review of the actual clip.

**CI caveat (2026-11-11):** The first PR #410 Actions attempts failed before
any steps started (empty step lists and no runner assigned); a retry behaved
the same. This is an infrastructure/runner scheduling blocker, not a confirmed
test-code failure. The new smoke tests have not been verified by CI.

## Frozen-video guard (2026-11-11)

`motion_validation.py` runs CPU-only FFmpeg decoded-frame checksums
(`framemd5`) after the normal ffprobe container/frame validation. The
executor now rejects an 81-frame MP4 whose decoded frames are all identical:
a still image encoded as video is **not** treated as animated. Regression
tests generate both frozen and genuinely changing 81-frame synthetic MP4
fixtures and check that an 80-frame clip fails the exact-frame rule.
These synthetic fixtures contain no Zoe character and do not use AI.

Frame checksum variation only establishes changes in decoded pixels. It does
**not** prove fluid natural character movement, character/face consistency,
mouth sync, camera stability or an actual Wan GPU render. These need further
objective metrics and visual review.

CI currently cannot verify this branch because jobs on **both the branch and
unrelated main workflows** fail before any job steps begin; recent job records
show no assigned runner and no logs. Manual retries reproduce the condition.
Diagnose GitHub Actions runner availability, repository/organization Actions
settings and billing/usage limits in the repository owner's GitHub UI before
relying on a new green CI status. A resolved GitHub-wide incident on Nov 10
does not independently establish the cause of the Nov 11 job-start failures.

## Atomic publication of validated clips (2026-11-11)

`executor.py` now exports into a unique temporary file in the requested
output directory. It checks the exact frame count, decode/format metadata and
decoded-frame variation **before** replacing the requested output path. Only
the fully validated artifact is published via same-directory atomic replace.
A failed encoding, invalid metadata or frozen-video rejection cleans up the
staging file and leaves any existing output video untouched. An unsuccessful
first render publishes no target file. `test_wan_animate_2_atomic_output.py`
covers these branches with mocked Diffusers, not a real GPU.

This is an atomic *file publication* guarantee for normal process failures,
not a durability guarantee against sudden power loss; simultaneous writers
to the same target also require queue-level coordination. CI remains blocked
by pre-step GitHub Actions failures; no GPU rendering is claimed.

## Aligning CUDA execution with official Diffusers (2026-11-11)

Before attempting a GPU render, the executor was adjusted to follow the
official Wan-Animate-2 ModularPipeline example rather than transferring the
entire loaded model to CUDA. For CUDA execution, it now:

1. Requires `torch.cuda.is_available()` and bf16 support; there is no
   unverified fp16 CUDA fallback.
2. Calls `transformer.enable_group_offload(onload_device=torch.device("cuda"),
   offload_device=torch.device("cpu"), offload_type="block_level",
   use_stream=True)` after loading model components.
3. Places the text encoder, image encoder and VAE on CUDA separately.
4. Runs `transformer.compile_repeated_blocks(fullgraph=False)` before inference.
5. Requests `output="videos"` from the modular call and accepts direct video
   lists (as in the official example) as well as structured output wrappers.

Official source: https://huggingface.co/docs/diffusers/main/en/api/pipelines/wan_animate_2

The upstream documentation explains that the transformer and reference K/V
cache cannot co-reside on a single 80 GB GPU at the documented default
resolution. Streaming offload mitigates that pressure, but needs suitable
CUDA memory, host RAM, attention support, Torch compilation and locally cached
model components. **This remains an offline-reviewed implementation, not a
verified GPU render.** `test_wan_animate_2_cuda_offload.py` uses mocked
components to verify the offloading calls, bf16 gate and output contract.

## Read-only GPU host preflight (2026-11-11)

Before considering an actual CUDA render, inspect the host from the
**same Python environment** that would run Wan-Animate-2:

```sh
python -m Zoeanimation.adapters.wan_animate_2.hardware_preflight --preset distilled
```

The JSON report checks FFmpeg/ffprobe availability, Python version, Torch,
Diffusers >=0.42.1, CUDA/BF16 availability, GPU memory and system RAM, and
presence of a plausible local Hugging Face model snapshot. The snapshot
probe only inventories manifest and safetensors paths; **it does not verify
that every checkpoint shard/component is complete**. The report always
sets `generation_ready: false`, even when no immediate blocker is detected.
It never installs packages, downloads weights, reads model bytes, or renders.

The optional `--cache-root /absolute/path/to/hub` points at a Hugging Face
**hub cache root**. Without it, HF_HUB_CACHE, HF_HOME, XDG_CACHE_HOME and
the standard user cache are checked in that order.

The usual smoke-command dry run still does not import Torch. Add
`--host-report` to include diagnostic information in its report; add
`--execute --confirm-model-load` **only** on a supported owner-controlled
CUDA host. Executing now runs the preflight first and fails closed on listed
blockers before loading the model. A model snapshot being listed is not a
completeness or sufficient-memory guarantee; any actual CUDA render still
requires direct validation and visual review of Zoe.

`test_wan_animate_2_hardware_preflight.py` covers observed/failing GPU,
missing/partial local model cache, Diffusers versions and fail-closed status.
`test_wan_animate_2_smoke.py` additionally covers opt-in host-reporting and
render blocking. GitHub Actions on this PR and unrelated `main` continue to
fail at job startup (zero steps/no runner), so the new tests cannot yet be
claimed as passing in CI.

## Validate Zoe source media before loading a checkpoint

The CUDA executor now calls `input_validation.validate_inputs()` before
`ModularPipeline.from_pretrained()`. Using **real** FFmpeg/ffprobe decoding,
the check requires a decodable reference image and a driving video with at
least the requested segment length (81 decoded frames by default). It checks
that the driving-video FPS is positive, validates image/video dimensions, and
rejects corrupt, missing, or truncated inputs. No inference, downloads, or
output-file changes occur during this check. Non-CUDA execution is still
experimental and does not use this CUDA-specific guard.

Six real FFmpeg regression tests were independently run in a local scratch
environment on 2026-11-11: **6/6 passed**, including correct 81-frame footage,
80-frame rejection, corrupt image/video, missing input, and missing FFmpeg.
The matching tests were added to
`tests/test_wan_animate_2_input_validation.py`; CUDA mocking tests also
assert the validation runs before model loading. These observations are
**not** a full repository CI run or proof of Zoe GPU animation.

## Reference aspect ratio and driving-FPS correctness (2026-11-11)

The official Wan-Animate-2 Diffusers pipeline interprets `width * height`
as the **target video area**, then resolves output dimensions to the
reference image's aspect ratio (with alignment rounding). A tall Zoe
reference must **not** be rejected simply because the decoded result is not
literally 640x800. The CUDA executor passes the decoded reference-image
dimensions to `validate_video_artifact()`, which checks the ratio and
reasonable area bounds while recording the **actual decoded width/height**.
Existing callers without a reference retain the strict dimension check.
The smoke command also uses aspect-aware validation for its final report.

The driving video can have a different capture frame rate from Zoe's 24-FPS
output; Diffusers resamples the supplied motion based on
`driving_video_fps`. Input validation therefore checks the **time duration**
required for exactly 81 output frames (3.375 seconds at 24 FPS), not merely
the source's raw frame count. For example 81 frames at 30 FPS lasts only 2.7
seconds and is rejected; 101 frames at 30 FPS is about 3.367 seconds and is
accepted within half an output-frame tolerance. Longer source footage must
be trimmed or retimed before the single-segment smoke test. This is a strict
single-segment diagnostic, not yet a long-form rendering service.

Offline mock tests cover accepted/rejected portrait aspect ratios and area.
Real FFmpeg regressions include a decoded 81-frame portrait output with a
different W/H from the requested target-area settings, plus source-video
duration cases at 8, 24 and 30 FPS. These are authored CI tests; **GitHub
Actions remains blocked before any steps start**, so they are not yet a
confirmed passing CI run.

Official behavior: https://huggingface.co/docs/diffusers/main/en/api/pipelines/wan_animate_2

## Render evidence and source protection

The smoke command now reports SHA-256 content fingerprints and byte lengths
for the reference image and driving video, plus the selected preset, prompt
and inference steps. On execution it fingerprints the verified output and
compares the source fingerprints before and after rendering. Changed sources
make provenance inconclusive (generation_verified is false). These hashes
are evidence of observed file contents, not proof of character likeness,
the exact bytes consumed throughout generation, or deterministic reproduction.
Visual review is explicitly required even on successful execution. The executor
also rejects output paths resolving to either input, including hard links,
so a render cannot replace the driving video or reference artwork.
The four standalone fingerprint tests passed locally; integrated tests and
GPU generation still require verification. No credentials or file contents
are included in the fingerprint report.

## Human visual review of the 81-frame smoke clip

After generating a clip, prepare a separate review bundle:

```sh
python -m Zoeanimation.adapters.wan_animate_2.visual_review \
  --reference /absolute/path/zoe.png \
  --video /absolute/path/zoe-smoke.mp4 \
  --destination /absolute/path/zoe-smoke-review
```

The command requires FFmpeg and ffprobe, not a GPU. It independently checks
for one video stream, 81 decoded frames and an average frame rate of 24 FPS.
It produces a fitted reference thumbnail, a 3x3 contact sheet sampling
zero-based frames 0, 10, ... 80, and `review.json` containing nominal frame
times, SHA-256 source fingerprints and five pending human-review criteria:
identity, head rotation, eyes/blinking, body movement and continuity. The
reference and video must remain unchanged during extraction. Existing review
directories are rejected, and failed extraction does not publish a bundle.

The contact sheet is a visual inspection aid, not a render or automated
identity score. Use the full original reference and full video playback to
inspect subtle detail, blinking, temporal motion and identity. No criterion
is automatically approved. The reference supplied to this command still
needs to be the owner-approved canonical artwork.

Five real CPU FFmpeg tests passed independently on Python 3.13.5 using
synthetic footage. Local Git blob hashes for the new review module, test
module and existing provenance dependency matched the committed files.
This verifies the bundle and failure handling, not Zoe's appearance or a
GPU-generated animation. Full CI remains blocked until the runner starts.

## Select the canonical Zoe v5.10 reference

Use `--canonical-root /absolute/path/to/ZoeOS` instead of
`--reference-image` in the smoke command or `--reference` in the review
command. For example, from the checkout:

```sh
python -m Zoeanimation.wan_animate_2_smoke \
  --canonical-root "$PWD" \
  --driving-video /absolute/path/full-body-motion.mp4 \
  --output /absolute/path/zoe-v510-smoke.mp4 --host-report

python -m Zoeanimation.adapters.wan_animate_2.visual_review \
  --canonical-root "$PWD" \
  --video /absolute/path/zoe-v510-smoke.mp4 \
  --destination /absolute/path/zoe-v510-review
```

The resolver checks the primary-avatar manifest for Zoe v5.10.00 and
pins `character/source_art/zoe-v510/aligned/Composite_Transparent.png`
to the exact SHA-256 of the repository PNG (256933 bytes). Both commands
record the canonical reference metadata and compare the observed input hash
to the pin before processing. The static composite is an animation source,
not the embedded-sprite-canvas live renderer; no character DNA, avatar
renderer or voice state is changed. A future approved artwork revision
requires an explicit reviewed update to the pin. Arbitrary reference
images remain available through the separate original reference options,
but their reports do not claim canonical selection.

For the first full-body motion test, use a driving clip with the entire
body visible, one natural head turn, coordinated eye movement, and a
controlled weight shift. The smoke input must represent 81 frames at
24 FPS (3.375 seconds); trim/retime a suitable owner-approved clip before
execution. Review the full motion clip as well as the sampled contact sheet.
The source pin verifies bytes, not likeness or successful motion transfer.
Five local resolver tests passed against fixtures; the exact production PNG
hash was independently computed from the GitHub blob. The new CLI
integration and real GPU generation remain unverified.

## Prepare a driving-motion segment

For an owner-approved full-body motion recording, choose a starting point
with at least 3.375 seconds of remaining footage:

```sh
python -m Zoeanimation.adapters.wan_animate_2.prepare_motion \
  --source /absolute/path/full-body-recording.mp4 \
  --start-seconds 0.5 \
  --output /absolute/path/prepared-motion.mp4

python -m Zoeanimation.wan_animate_2_smoke \
  --canonical-root "$PWD" \
  --driving-video /absolute/path/prepared-motion.mp4 \
  --output /absolute/path/zoe-v510-smoke.mp4 --host-report
```

The preparer trims and resamples to exactly 81 decoded frames at 24 FPS,
exports H.264 MP4, checks decoded-frame variation and source/output SHA-256,
and publishes a new destination without overwriting existing files. Audio
is deliberately removed for the motion-only smoke test. Odd dimensions are
padded by at most one pixel per axis. No playback-speed change, looping, or
intentional temporal extension is applied; normal FPS resampling can drop
or duplicate frames. Publication requires same-filesystem hard-link support.
Synthetic motion fixtures do not establish human pose or movement quality.

Local verification: five real FFmpeg preparation tests and two canonical
workflow integration tests passed (7/7, Python 3.13.5). Integration used a
test-only pinned synthetic reference and synthetic moving footage; the
smoke command was dry-run only and the review bundle was generated from
synthetic footage, not a model render. Source files and tests matched their
repository Git blob hashes. Production canonical artwork is unchanged.
No suitable genuine full-body driving video was present in the inspected
branch tree; a real owner-approved recording and compatible CUDA host are
still required.

## Capture a CPU rig preview without a human driving video

An isolated Chromium instance can capture the actual checked-in v5.10
source-art canvas at fixed frame times. On a local ZoeOS checkout with
Python Playwright, an installed Chromium browser and FFmpeg/ffprobe:

```sh
python -m Zoeanimation.adapters.wan_animate_2.rig_capture \
  --root "$PWD" --output /absolute/path/zoe-v510-rig-preview.mp4
```

Use `--chromium /path/to/chromium` if using a system Chromium rather than
the Playwright-managed browser. No installation, model download or GPU
execution occurs in the command. The pinned HTML checksum must match the
repository's declared v5.10 primary source asset. The capture waits for all
17 embedded artwork layers, samples eight limb angles at frames 0–80
(neutral, gentle asymmetric arm/leg motion, neutral), and encodes 700x1000,
24 FPS, 81-frame MP4 on a light neutral background. It validates exact
frame count and decoded pixel variation before publishing a new path.
The original rig source is not modified; existing outputs are rejected.

This is a **rig preview**, not a Wan result, human pose-driving clip,
or proof of anatomical quality. Head rotation/gaze are not controlled by
this eight-angle source interface. The isolated capture does not load the
live ZoeOS foot-contact/anatomical adapters, so no physical balance,
foot-lock, seam or full runtime equivalence claim is made. Use the review
bundle to inspect the eventual actual-source clip.

Independent local verification: three capture tests passed using a test-only
canvas fixture in real Chromium and FFmpeg; the capture module and test
file match their committed Git blobs. The local test harness used minimal
FFmpeg/ffprobe validator substitutes, so the committed integration with
the full production validators and actual pinned v5.10 HTML has not yet
been executed. No genuine Zoe preview or Wan render is claimed.


## Actual v5.10 rig capture verification (2026-11-13)

The previously untested actual-source capture was completed locally using
the source snapshot from successful GitHub Actions run 42832723602
(artifact 13771063911, archived commit a3929ed9fa83203751be128d80aa3aa976a329ac).
The nested source archive's SHA-256 matched SHA256SUMS.txt. The extracted
primary HTML matched the pinned SHA-256
`8366a42bc6612f4469f27d67700b22c9cd434457ef90a5fdec0d076da2726f86`
and the composite matched its canonical pin. The current capture module
and production artifact/motion validators were reconstructed locally
and verified against their Git blob hashes before execution.

Actual output: 700x1000 H.264 MP4, 81 decoded frames at 24 FPS, 3.375 s,
81 unique decoded frame checksums. Preview SHA-256:
`d7a5470759661f8b6c49fc5484f209395377e432e14d12db4da55efcc8771159`.
The resulting file was delivered to the owner in the development chat,
not checked into this repository. Sampled frames showed the actual
source character and gentle limb movement, with static face/head and
visible sprite joint seams. No natural-motion, physical foot-lock,
facial movement or AI-generation approval is implied.

The newly expanded rig-capture test suite passed 4/4 locally using actual
Chromium and FFmpeg, including the unmodified pinned source-art test and
the earlier fixture tests. The exact test file Git blob was verified
before the run. Full GitHub Actions remains blocked at job startup.
No Wan GPU render, production deployment or primary artwork change occurred.


## Isolated canonical head-roll preview

```sh
python -m Zoeanimation.adapters.wan_animate_2.head_preview \
  --root "$PWD" --output /absolute/path/zoe-head-roll.mp4
```

Use `--chromium /usr/bin/chromium` for a system browser. The tool verifies the
same primary HTML SHA-256 as the full-body capture, waits for the 17 source
sprites, and applies a reversible canvas transform in a separate browser
page to head layer 1 and hair layers 0, 15 and 16. The head/hair group
rotates around (350,218) in the source's 700x1000 canvas. The 81-frame
sequence moves from neutral through +4 degrees, neutral, -4 degrees,
and neutral. It captures a 640x448 close-up without modifying source
artwork, torso transforms, character state, or the live renderer.

Actual canonical-artwork verification: 81 decoded frames, 81 distinct
decoded checksums, 24 FPS, 3.375 s. MP4 SHA-256:
`9daabf84b2b90f46b560277a95fc58d75af2b163c30d43284e045b81145ea875`.
The MP4 and five-frame contact sheet were delivered in the development
conversation, not committed as binaries. All three head-preview tests
passed locally using real Chromium and FFmpeg, including actual source
capture, checksum rejection, and preservation of existing outputs/source.
This is rigid 2D roll, not perspective yaw, gaze, eyelid movement, hair
physics, or Wan generation. The neck pivot is a prototype calibration;
a full-body integration and neck seam review remain necessary.
