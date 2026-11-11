# Zoe Animation Studio: self-sufficient and self-made roadmap

**Purpose:** evolve Zoe Animation Studio from a local orchestration layer for external generators into a private, locally operated animation workstation with project-owned tooling, render pipeline, animation controls and eventually project-trained/project-owned models.

This roadmap does not imply that a foundation video model can be trained from scratch on a typical workstation. Zoe's own animation application, UI, timeline, motion controls, composition, pipeline, assets and adapter contracts can be authored by the project; model development can progress from fine-tuning/LoRA to research/training when compute and data allow.

## Design principles

- Private and local-first: no required cloud inference, account, SaaS or third-party hosted generation.
- Own the application logic and authored UI; third-party model execution is an optional plugin, never the app's identity.
- Explicit model and adapter selection. No silent fallback to another model or external service.
- Upstream code and model weights remain external and are downloaded/managed in user-owned local storage.
- Separate license/policy approval, dependency setup, hardware capability, model integrity, and actual render validation.
- Stable project format and artifact provenance; deterministic project settings and reproducible steps where models permit.
- Fail closed for excluded or unvalidated backends. UK licence exclusions are not overrideable by networking tricks.
- Offline test suite must not load huge checkpoints or require GPU.

## Work tracks

### Track A — adapter integration and safe execution (first)
1. Wan-Animate-2 adapter contract and optional executor.
2. Update dependency preflight for Diffusers 0.42.1 security target.
3. Hardware profiler: GPU/VRAM, RAM, CUDA/ROCm/MPS, BF16/FP16/FP8, attention kernels and disk cache.
4. Model manager: explicit upstream sources, resumable downloads, checksums when upstream publishes them, safe paths, storage inventory, cache lifecycle.
5. Process isolation, cancellation, logs, progress events, job queue and resource cleanup.
6. Video artifact validator: decode checks, frames, duration, dimensions, codec, metadata and output provenance.
7. Real local smoke renders and adapter quality benchmarks.

### Track B — a genuinely self-made animation workstation
1. Standalone local studio UI and project library, while keeping ZoeOS bridge stable.
2. Project file format: character/reference assets, scenes, clips, prompt versions, model selections, render settings and output lineage.
3. Timeline: clip trim, split, reorder, loop, retime, frame-rate conversion, transitions and audio lanes.
4. Character controls: reference lock, pose guides, facial expression controls, camera/viewpoint, motion intensity and seed controls.
5. Scene/compositing: layers, alpha/masks, background, lighting/color, image-to-video, clip-to-clip and generated frame repair.
6. Render queue: pause/resume/cancel, previews, progress, retry and clear error explanations.
7. Asset browser: Zoe character versions, approved references, outfits, backgrounds, motion clips and reusable prompt recipes.
8. Native tools: keyframe interpolation, optical-flow-assisted retiming, frame interpolation, upscaling, denoising and audio alignment, each as independently testable local modules.
9. Project backup, migration, export formats, offline installer and machine-specific setup wizard.

### Track C — own the motion and character pipeline
1. Build a small authored motion library and a format-neutral skeletal/face control representation.
2. Create reference-to-rig tools to map Zoe's approved character assets to consistent rig coordinates.
3. Train/finetune permitted models on curated, consented/licensed motion and character data; document provenance and remove private source media from datasets unless explicitly approved.
4. First owned model target: compact pose/face/motion conditioning, not a full text-to-video foundation model.
5. Next target: Zoe-specific identity/appearance LoRA or small finetune with versioned evaluation sets.
6. Long-term: investigate locally trained motion diffusion/transformer models and distillation, with compute and dataset feasibility checkpoints.

## First milestone acceptance checklist

- [ ] Wan-Animate-2 request schema is typed and adapter ID stays separate from model preset ID.
- [ ] Reference image and driving video validated as local user-selected assets.
- [ ] Adapter uses official Diffusers ModularPipeline API or an official ComfyUI graph, not guessed API names.
- [ ] Dependency preflight reports installed / needs setup / needs validation / blocked distinctly.
- [ ] Explicitly selected model cannot route to unrelated adapter.
- [ ] License registry shows Apache-2.0, UK personal use permitted under reviewed terms, upstream assets external.
- [ ] CPU-only contract tests pass without torch, diffusers, model downloads or network.
- [ ] Actual local GPU render has been run, decoded and inspected before readiness flag is promoted.
- [ ] Base and distilled presets are separately selectable; no claim of real-time Lite unless exact checkpoint is supported and measured.

## Non-goals and exclusions

- Do not incorporate HunyuanVideo while its current licence excludes the UK.
- Do not incorporate Wav2Lip while the applicable public code/model terms remain outside Zoe's project allowance.
- Do not bundle third-party weights in Zoe source releases.
- Do not claim self-sufficiency merely because third-party models are installed. "Self-made" means Zoe's studio, tools, assets and progressively trained components are project-owned, with third-party engines clearly optional.

## Progress record

- 2026-11-02: Added Wan-Animate-2 policy registration and adapter integration specification in `Zoeanimation/adapters/wan_animate_2/`; raised Diffusers recommended target to 0.42.1 for upstream security patch. Executable adapter and local hardware render remain next milestones.
