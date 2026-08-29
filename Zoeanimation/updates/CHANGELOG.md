# Zoe Animation Studio Update Log

## 2026-08-29 — Module boundary introduced

- Added the dedicated `Zoeanimation/` folder as the home for Zoe Animation Studio update metadata and future adapter-specific work.
- Moved volatile upstream compatibility data into `Zoeanimation/config/upstreams.json`.
- Kept the stable ZoeOS bridge under `zoe_animation/` so normal animation updates do not require edits to core orchestration.
- Preserved external-upstream handling for third-party code and model weights.
- Current compatibility state includes LTX-2 1.2.0 / LTX-2.5, Diffusers 0.40.0, ComfyUI 0.33.1, Wan2.1/Wan2.2, CogVideoX, LivePortrait and legacy LTX-Video.
- HunyuanVideo remains excluded while its licence excludes the UK.
- Wav2Lip remains excluded under the current project integration rule.

Future Zoe Animation Studio-specific compatibility, adapter and model changes should be recorded here.
