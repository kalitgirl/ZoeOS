# Zoe Animation Studio Update Log

## 2026-08-31 — HunyuanVideo conditional enablement

- Added official Tencent HunyuanVideo-1.5 as a conditional Zoe Animation Studio backend for T2V and I2V.
- Kept all Hunyuan code and model weights external to ZoeOS; the adapter points to the official Tencent upstream repository.
- Recorded Tencent's current licence Territory as worldwide excluding the European Union, United Kingdom and South Korea.
- Added a runtime `territory_override_confirmed` routing gate. Hunyuan remains unavailable unless the user explicitly confirms that the generation is actually occurring inside Tencent's permitted Territory.
- This gate overrides ZoeOS's previous blanket block only; it does not alter, bypass or supersede Tencent's licence and must not treat VPN/IP location as territorial proof.
- Recorded the official HunyuanVideo-1.5 minimum of 14 GB GPU memory with model offloading.
- HunyuanVideo is now listed as a conditional backend rather than an excluded backend. Wav2Lip remains excluded under the current project integration rule.

## 2026-08-31 — LTX-2 1.3.0 compatibility refresh

- Updated the preferred LTX-2 upstream compatibility target from 1.2.0 to 1.3.0 while keeping LTX-2.5 as the model family.
- Recorded the LTX-2 1.3.0 breaking adapter changes: video pipelines now return `PipelineOutput`; DFR now uses distilled checkpoint inputs and renamed temporal upscaling flags; removed decoder/DFR APIs must not be called by future Zoe executors.
- Kept the official-upstream policy: Zoe downloads/uses Lightricks code and weights externally rather than redistributing them inside ZoeOS.
- LTX-2.x licence remains compatible with private local UK personal use and must be reassessed before distribution, public release, paid use, SaaS use or ZoeOS distribution.
- Observed official ComfyUI v0.34.0 (2026-08-26), but retained Zoe's tested v0.33.1 recommendation because open upstream reports currently describe v0.34.0 video masking/context regressions.
- Diffusers remains at 0.40.0. No new official change requiring a Zoe update was found for legacy LTX-Video, Wan2.1/Wan2.2, CogVideoX or LivePortrait.
- HunyuanVideo was excluded at the time of this check because its current licence excludes the United Kingdom; the later conditional-enable change above replaces that blanket project block with a runtime territory-confirmation gate.
- Wav2Lip remains excluded under the current project integration rule while its public code remains restricted to personal/research/non-commercial use.

## 2026-08-29 — Module boundary introduced

- Added the dedicated `Zoeanimation/` folder as the home for Zoe Animation Studio update metadata and future adapter-specific work.
- Moved volatile upstream compatibility data into `Zoeanimation/config/upstreams.json`.
- Kept the stable ZoeOS bridge under `zoe_animation/` so normal animation updates do not require edits to core orchestration.
- Preserved external-upstream handling for third-party code and model weights.
- Current compatibility state includes LTX-2 1.2.0 / LTX-2.5, Diffusers 0.40.0, ComfyUI 0.33.1, Wan2.1/Wan2.2, CogVideoX, LivePortrait and legacy LTX-Video.
- HunyuanVideo was excluded while its licence excludes the UK; see the 2026-08-31 conditional-enable entry for the later project policy change.
- Wav2Lip remains excluded under the current project integration rule.

Future Zoe Animation Studio-specific compatibility, adapter and model changes should be recorded here.
