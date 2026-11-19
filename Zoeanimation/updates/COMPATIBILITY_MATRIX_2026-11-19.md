# Zoe Animation Studio — staged upstream compatibility matrix (2026-11-19)

This is a review and regression checklist, **not** a claim that a runtime, GPU, model licence or release has been validated. PR #419 stays draft until its existing gates pass.

## Diffusers v0.43.0 candidate (current pin: >=0.42.1,<0.43)
- Keep the 0.42.1 component-loading security fix; do not downgrade.
- In a separate Python >=3.11 environment, resolve dependencies and test imports.
- Test DiffusionPipeline, AutoModel and ModularPipeline component resolution, including rejection of untrusted component declarations.
- Test Wan2.2 and Wan-Animate-2 modular blocks, pipeline construction, input defaults, offloading and output decoding.
- Test LoRA loading, attention backend choice and checkpoint round trips.
- Verify smoke generation on supported GPU and compare representative saved outputs.
- Do not promote the version cap until all checks pass.

## ComfyUI v0.46.0 candidate (current baseline: 0.33.1)
- Use a separate test checkout and isolated environment; do not overwrite the working install.
- Inventory saved workflow node types, especially Wan partner nodes moved to Comfy Router.
- Confirm that Comfy Router partner nodes and cloud-backed integrations are **not** mistaken for locally runnable engines or authorised remote processing.
- Validate LTX AlphaGen, SDR-to-HDR, reframing and upscaling nodes only where the exact upstream model/weight licence permits private UK use.
- Test video concatenation frame rate/audio, deflicker and output continuity.
- Confirm removal of DirectML does not affect any intended host.
- Recheck known black-first-frame regression before promoting a version.
- Run old workflows, node-schema diff, video output tests, and rollback test.

## Licence and distribution gates
- LTX-2/2.5: code and weights must be reviewed separately; external official upstream adapter, no bundled weights; keep existing licence gate pending clarification.
- HunyuanVideo: blocked for UK territorial exclusion.
- Wav2Lip: excluded under Zoe's current integration policy.
- CogVideoX: model-variant-specific permissions required.
- LivePortrait: detector/InsightFace weight restrictions remain a gate.
- No public release, commercial use, SaaS or distributed ZoeOS use without a fresh licence review.

## Host and readiness gates
- Intel macOS is not a supported official pip target for modern Torch >=2.6.
- Hardware candidate status does not imply generation-ready.
- Keep the UI and rig usable if no local generation engine is available.
- Test actual target host, dependencies, GPU/VRAM, model weights, and video rendering.

## Merge gate
- Existing CI failures with missing logs must be diagnosed rather than bypassed.
- Record exact versions, test outputs, hardware and rollback plan before promoting either candidate.
