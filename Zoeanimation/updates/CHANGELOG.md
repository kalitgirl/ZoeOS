## 2026-11-09: LTX-2 v1.6.1 and ComfyUI regression recheck

- Refreshed the future LTX-2.5 code target from official v1.6.0 to v1.6.1 (released 2026-11-05). This patch adds SMPTE ST 2065-1/AP0 EXR HDR colour-space support, improves sub-black AP1-to-output-colour conversion, and fuses bias-free linear+tanh GELU for LTX-2.5. It also changes the Python-call contract for Dub-It and TI2VidTwoStagesHQ: callers should explicitly wrap inference in `torch.inference_mode()`. These changes are recorded as upstream target metadata only; LTX-2.5 remains disabled/conditional in Zoe's router pending Lightricks' written clarification of Attachment A §20. No upstream code or weights are bundled.
- Rechecked official ComfyUI v0.44.0 and the official version-bump commit for source version v0.44.2 dated 2026-11-06. The latest GitHub Releases object remains v0.44.0; v0.44.2 is recorded in `comfyui_version.py`/`pyproject.toml`. Open Potential Bug #17618 (reported 2026-11-08 on a v0.44.2 build) says `LTXVImgToVideo` first-frame anchoring fails, with roughly the first 30 frames black. This report is not reproduced or resolved here. Keep the tested recommendation at 0.33.1; stage v0.44.2 for workflow regression testing only, not as installed or validated.
- Diffusers remains at the security-recommended v0.42.1 (2026-10-27), which fixes component-library resolution in `from_pretrained` to prevent a `trust_remote_code` bypass. The Wan-Animate-2 profile retains the `diffusers>=0.42.1` floor. This security pin is already represented on the current adapter-foundation branch.
- No Wan2.1/Wan2.2, CogVideoX or LivePortrait upstream release or licence change requiring a family-level policy change was found. The CogVideoX model terms are variant-specific: official upstream states CogVideoX-2B (Transformer and VAE) is Apache-2.0, while CogVideoX-5B T2V/I2V uses the separate CogVideoX Model License (academic-research permission; commercial registration; ordinary private hobby scope not expressly granted). Keep the generic CogVideoX family disabled until the adapter can pin and enforce an exact variant; a future CogVideoX-2B-specific profile may be eligible for personal UK use. Check the exact model card/license for each 1.5/5B checkpoint before enabling. LivePortrait remains disabled while its default InsightFace detector weights are limited to non-commercial research and do not expressly cover ordinary hobby animation. Wan's existing Apache-2.0/UK personal-use posture remains. HunyuanVideo remains excluded for UK territory and Wav2Lip remains excluded by project policy.
- Licence check: no LTX-2.5 UK territorial exclusion identified, but the private-tool competitor-clause question remains unresolved. Gmail search found no response from Lightricks Licensing in the last 14 days; keep the adapter gated until written clarification. Recheck before public release, distribution, paid use, SaaS or ZoeOS distribution.
- Metadata and changelog refresh only. No model download, installation, GPU inference, render/decode, visual inspection or local ComfyUI regression test was performed.

## 2026-11-05: LTX-2.5 upstream refresh and private-use licence review

- Updated the LTX-2 code/package target from 1.3.0 to official upstream v1.6.0 (released 2026-11-04). It adds optional source-audio conditioning/refinement to IC-LoRA, fixes STG attention gating for video/audio, and adds typed segmented-media encoding including ProRes 4444. Recorded its breaking API changes for a future adapter: initial video/audio latent constructors now use `pixel_shape=VideoPixelShape(...)`, shared `active_weights` replaces `DiffusionStage.resident()`, and denoiser context arguments move to `ModalitySpec.context` or per-call.
- Rechecked the current LTX-2.x Community License, dated 2026-08-11 and amended 2026-10-29. Section 2.2 expressly permits an individual's personal hobby/recreational use when unconnected to commercial activity, and no UK territorial exclusion is stated. However, Attachment A §20 separately restricts applications directly competing with Lightricks commercial products or designed to replace/substitute its offerings without a separate commercial license. Whether Zoe's private, local, non-distributed Animation Studio is in scope is unclear, so LTX-2.5 is now conditional/disabled in routing pending written clarification. If later cleared, preserve safety/security measures, disclosures, metadata, watermarking, content provenance and latent-disclosure features; code and weights remain external upstream assets.
- Confirmed official LTX-Video is now a legacy, non-active-development repository and LTX-2.5 supersedes it for new projects. Retained the old adapter only for v0.9.x reproduction; the code is Apache-2.0 while checkpoint weights remain under separate model terms (including LTXV Open Weights License 0.X for v0.9.6+).
- Corrected the read-only preflight to accept dated adapter/model revisions when every package distribution has an explicit version constraint; semantic version parsing is skipped unless a pinned target is actually needed. Added offline tests for the Wan-Animate-2 Diffusers floor and CogVideoX/LivePortrait personal-use gates.
- Kept Diffusers at the official security target 0.42.1 (2026-10-27 component-resolution / `trust_remote_code` bypass fix). Tightened the Wan-Animate-2 preflight's Diffusers minimum to 0.42.1 so the adapter cannot pass its compatibility check on the older 0.40.0 baseline.
- Reviewed official ComfyUI v0.44.0 (2026-11-04): it adds a VAE compute-dtype node, fixes the LTX-2.5 diffusion-VAE decoder dtype crash, and adds ProRes/chroma-subsampling export. Kept the tested recommendation at 0.33.1 pending workflow regression checks; a new upstream report (#17517) describes an unverified VFR/SPS-timed video FPS metadata problem. v0.44.0 is a staged test candidate, not marked installed or validated.
- Reassessed model terms for Zoe's private UK personal-use context. LTX-2.5, CogVideoX and LivePortrait are now disabled/conditional in routing until their relevant model-use scope is clarified. CogVideoX's separate model licence expressly permits academic research but does not clearly grant ordinary private hobby use; no UK territorial exclusion is listed. LivePortrait code remains MIT, but its default InsightFace detector weights are non-commercial-research-only and do not expressly cover private hobby animation; no UK territorial exclusion is identified. Wan2.1/Wan2.2 remain Apache-2.0 with no UK territorial exclusion identified.
- HunyuanVideo remains excluded because Tencent's licence excludes the UK. Wav2Lip remains excluded under the project integration policy. No upstream code or model weights were bundled.
- This is a metadata, routing-policy, and preflight validation refresh only. No model installation, GPU inference, visual render, or Xcode test was executed; generation readiness remains unverified.

## 2026-11-02: Wan-Animate-2 request contract

- Added a pure-standard-library typed request contract and review-only plan builder for the reference image, driving video, prompt, base/distilled preset, output dimensions/FPS, segment length and sampling steps.
- Validates local absolute image/video paths, supported file suffixes, prompt presence, bounded integer settings, and the 4k+1 segment frame rule. Distilled mode defaults to 10 steps with guidance scale 1.0; base defaults to 40 steps with CFG guidance. Plan remains `needs_validation` and `generation_ready=false`.
- Added offline unit tests for successful plan creation and invalid input rejection. No Diffusers/Torch import, model download, GPU operation or output rendering occurs.

## 2026-11-02: Wan-Animate-2 read-only dependency preflight

- Added a preflight profile that checks the pinned Diffusers target and upstream Python 3.11 / Torch 2.7.0 / torchvision 0.22.0 / torchaudio 2.7.0 requirements against the selected environment.
- Added offline unit tests for matching dependency metadata, missing Torch setup reporting, and the invariant that preflight never marks generation-ready.
- This remains an environment compatibility probe only. CUDA/VRAM, flash-attn, official checkpoint pairing, actual modular pipeline execution, output decode, and visual quality remain unverified. No install or GPU render was run in this session.

## 2026-11-02: Wan-Animate-2 adapter foundation and Diffusers security pin

- Registered official Wan-Animate-2 as a separate optional upstream adapter with private UK personal-use policy metadata, Apache-2.0 declaration, and future licence recheck triggers.
- Documented the planned reference-character plus driving-video workflow, base/distilled modes, Modular Diffusers API boundary, ComfyUI workflow reference, preflight and artifact-validation milestones.
- Kept upstream code and model weights external; this is metadata/specification only and does not claim an executable adapter, installed model, or GPU render.
- Updated Zoe's Diffusers target to 0.42.1, the official 2026-10-27 security patch for component resolution / trust_remote_code bypass. Regression validation of local workflows remains required.
- Preserved the UK HunyuanVideo exclusion and Wav2Lip project exclusion.

# Zoe Animation Studio Update Log

## 2026-10-06: In-app video backend installation

- Added install, start, repair and progress controls in ZoeOS Settings and Creations.
- Added asynchronous owner-session setup routes and a managed ComfyUI installation in ignored local runtime storage.
- Connected saved backend settings without restarting the app and enabled startup after an explicit install/start.
- Added owned-process cleanup, native parent lifetime tracking and restart coordination; existing external services retain their process ownership.
- Kept model inventory, hardware capacity and actual render validation separate from software installation.

## 2026-10-06: ChatBox Wan runtime and image attachments

- Connected the animation skill to a configurable ComfyUI executor and the ChatBox's trusted source-image attachments.
- Added native high/low four-step workflow construction, backend inventory preflight, uploaded-image conditioning, job polling and validated H.264 MP4 artifact publication.
- Adapted video export to the tracked ComfyUI 0.33.1 codec schema and the newer format schema. Completed artifacts have provenance and playback/download controls.
- Added a reproducible isolated ComfyUI installer and checksum-verified paired-LoRA downloads. Large base checkpoints remain separate setup prerequisites.
- Tested HTTP backend contracts and real video validation without claiming a Wan GPU inference run. Missing base weights or hardware remain visible setup blockers.

## 2026-10-06: Wan2.2 LightX2V four-step bucket profile

- Registered `KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket` as a Hugging Face storage bucket rather than a model repository.
- Recorded the high/low-noise LoRA filenames, sizes, download URLs, Xet identities and source-reported SHA-256 checksums. Kept base checkpoints, model weights and upstream example assets external.
- Added the source workflow's separate four-step sampler stages at CFG 1 and LoRA strength 1, under the existing Wan2.2/ComfyUI families.
- Added an offline profile API/CLI that distinguishes incomplete local assets from an available pair requiring validation. It never claims generation readiness or changes backend rankings.
- Added local setup documentation and regression checks. Real GPU generation and the production ChatBox animation executor remain unverified/unconnected.

## 2026-10-04: Wan2.2 LightX2V four-step model preset

- Registered the owner's `KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket` Hugging Face bucket, its paired high/low-noise LoRAs and source workflow settings.
- Added explicit model selection to the existing animation router, restricted to ComfyUI and the source's declared image-to-video/text-to-video tasks. The native Wan2.2 backend cannot load these paired LoRAs. A selected model cannot silently fall back to an unrelated backend or model.
- Added a read-only preparation plan and setup instructions for four steps, CFG 1.0 and separate high/low stages at LoRA strength 1.0. Base checkpoints, encoder, VAE and execution validation remain external requirements.
- Kept existing backend version recommendations and exclusions unchanged. No weights are bundled and no generation readiness or ChatBox execution is claimed.
- Added offline model-preset regression tests to the existing animation CI suite.

## 2026-09-11: Read-only dependency preflight

- Added an executable diagnostic API and JSON CLI inside the ZoeOS animation sub-skill, without changing core orchestration or the stable bridge.
- LTX-2 checks both installed package versions, recorded Torch/Transformers constraints, and torchvision/torchaudio presence. Diffusers checks its installed distribution version. ComfyUI reads a literal source version without importing or executing its checkout and checks the recorded Torch constraint.
- Kept version targets and exclusions unchanged; probes read the existing registry instead of embedding a second set of version pins.
- Added explicit missing, incompatible, unvalidated and passed states. Passing recorded dependency checks never claims GPU readiness, matching model/encoder weights, verified provenance or working generation.
- Added strict malformed-policy handling, bounded file reads, policy digests and offline regression tests. No models, network calls, installers or subprocesses run during inspection.
- Added a dedicated CI workflow for Python 3.10/3.11 plus the existing animation router smoke test. Packaging is an optional diagnostic dependency of the animation environment, not a new ZoeOS core dependency.

## 2026-09-10 — ComfyUI 0.35 review and licence-policy refresh

- Reviewed the official upstream repositories and release notes for Diffusers, LTX-Video, LTX-2, Wan2.1, Wan2.2, CogVideoX, LivePortrait and ComfyUI.
- ComfyUI v0.35.0 was released on 2026-09-09 with Zoe-relevant additions including LTXV generated-keyframe and Freeze Latent nodes, LTXV latent-guide support, Gemma4/quantized text-encoder fixes, HEVC video remux fixes, VideoTrim/VideoCrop nodes and WAN3-Prime support.
- Kept Zoe's tested ComfyUI recommendation at 0.33.1 for now. An upstream issue filed immediately after v0.35.0 reports a built-in video `SamplerCustomAdvanced` regression, and the previous 0.34.x video-regression hold has not yet been superseded by enough local validation. Re-test Zoe's LTX/video workflows before advancing the pin.
- Diffusers remains at the stable 0.40.0 release. Upstream main contains unreleased LTX-2 DFR/group-offloading work, but there is no newer stable Diffusers release requiring a Zoe adapter change.
- LTX-2 remains at 1.3.0. The current LTX-2.x licence grants a worldwide licence and expressly permits individual personal research, experimentation, learning, private study, hobby/recreational projects and personal entertainment when unconnected to commercial activity. Continue to use official upstream code and weights externally and reassess before distribution, public release, paid use, SaaS use or ZoeOS distribution.
- No new official release requiring a Zoe change was found for legacy LTX-Video, Wan2.1/Wan2.2, CogVideoX or LivePortrait.
- Updated the canonical CogVideoX repository URL from the former THUDM location to `zai-org/CogVideo`. Its code is Apache-2.0; model parameters have separate CogVideoX model terms with a worldwide grant, academic-research permission and separate commercial registration requirements. No UK geographic exclusion was identified.
- Updated the canonical LivePortrait repository URL from the former KwaiVGI location to `KlingAIResearch/LivePortrait`. LivePortrait code is MIT, while its licence notice states that the default InsightFace detection models are for non-commercial research only. No UK geographic exclusion was identified; keep model terms separate from the code licence.
- Rechecked HunyuanVideo 1.5. Tencent's current licence still expressly excludes the United Kingdom, so HunyuanVideo is again fully excluded from Zoe Animation Studio for the intended local UK use and must not be enabled through the previous runtime territory override.
- Rechecked Wav2Lip. Its public repository still states personal/research/non-commercial use only, so it remains excluded under the current Zoe integration policy.

## 2026-08-31 — HunyuanVideo conditional enablement

- Added official Tencent HunyuanVideo-1.5 as a conditional Zoe Animation Studio backend for T2V and I2V.
- Kept all Hunyuan code and model weights external to ZoeOS; the adapter points to the official Tencent upstream repository.
- Recorded Tencent's current licence Territory as worldwide excluding the European Union, United Kingdom and South Korea.
- Added a runtime `territory_override_confirmed` routing gate. Hunyuan remains unavailable unless the user explicitly confirms that the generation is actually occurring inside Tencent's permitted Territory.
- This gate overrides ZoeOS's previous blanket block only; it does not alter, bypass or supersede Tencent's licence and must not treat VPN/IP location as territorial proof.
- Recorded the official HunyuanVideo-1.5 minimum of 14 GB GPU memory with offloading.
- HunyuanVideo is now listed as a conditional backend rather than an excluded backend. Wav2Lip remains excluded under the current project integration rule.

> Superseded by the 2026-09-10 policy refresh above: for Zoe Animation Studio's intended local UK use, HunyuanVideo is now fully excluded again while Tencent's licence continues to exclude the United Kingdom.

## 2026-08-31 — LTX-2 1.3.0 compatibility refresh

- Updated the preferred LTX-2 upstream compatibility target from 1.2.0 to 1.3.0 while keeping LTX-2.5 as the model family.
- Recorded the LTX-2 1.3.0 breaking adapter changes: video pipelines now return `PipelineOutput`; DFR now uses distilled checkpoint inputs and renamed temporal upscaling flags; removed decoder/DFR APIs must not be called by future Zoe executors.
- Kept the official-upstream policy: Zoe downloads/uses Lightricks code and weights externally rather than redistributing them inside ZoeOS.
- LTX-2.x licence remains compatible with private local UK personal use and must be reassessed before distribution, public release, paid use, SaaS use or ZoeOS distribution.
- Observed official ComfyUI v0.34.0 (2026-08-26), but retained Zoe's tested v0.33.1 recommendation because open upstream reports currently describe v0.34.0 video masking/context regressions.
- Diffusers remains at 0.40.0. No new official change requiring a Zoe update was found for legacy LTX-Video, Wan2.1/Wan2.2, CogVideoX or LivePortrait.
- HunyuanVideo was excluded at the time of this check because its current licence excludes the United Kingdom; the later conditional-enable change above replaced that blanket project block temporarily. The 2026-09-10 review restored the full UK exclusion.
- Wav2Lip remains excluded under the current project integration rule while its public code remains restricted to personal/research/non-commercial use.

## 2026-08-29 — Module boundary introduced

- Added the dedicated `Zoeanimation/` folder as the home for Zoe Animation Studio update metadata and future adapter-specific work.
- Moved volatile upstream compatibility data into `Zoeanimation/config/upstreams.json`.
- Kept the stable ZoeOS bridge under `zoe_animation/` so normal animation updates do not require edits to core orchestration.
- Preserved external-upstream handling for third-party code and model weights.
- Current compatibility state includes LTX-2 1.2.0 / LTX-2.5, Diffusers 0.40.0, ComfyUI 0.33.1, Wan2.1/Wan2.2, CogVideoX, LivePortrait and legacy LTX-Video.
- HunyuanVideo was excluded while its licence excludes the UK; later policy history is recorded above.
- Wav2Lip remains excluded under the current project integration rule.

Future Zoe Animation Studio-specific compatibility, adapter and model changes should be recorded here.
