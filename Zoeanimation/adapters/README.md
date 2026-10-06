# Zoe Animation adapters

This directory is reserved for Zoe Animation Studio adapter-specific code, configuration, setup metadata and tests.

Each backend should remain self-contained and communicate with ZoeOS through the stable animation bridge rather than importing ZoeOS core internals directly.

Preferred pattern:

1. Adapter metadata and compatibility live under `Zoeanimation/`.
2. Third-party repositories and model weights are downloaded from official upstream sources into external/local caches, not committed into ZoeOS.
3. Adapter failures return structured errors to the generator router so another compatible backend can be selected.
4. New adapter versions should be testable independently before changing the stable ZoeOS bridge.

Current adapter families: LTX-2, legacy LTX-Video, Wan2.1/Wan2.2, CogVideoX, LivePortrait, ComfyUI and Hugging Face Diffusers.

The [Wan2.2 LightX2V setup notes](wan22/README.md) cover the paired LoRA set
from KaliyaTGirl's Hugging Face bucket. The `wan22_lightx2v_4step_uncensored`
preset supports model-aware routing and preparation through ComfyUI; the
`wan22-lightx2v-4step-uncensored` profile catalogs its assets and checks local
file presence. Both APIs require external setup and execution validation.
