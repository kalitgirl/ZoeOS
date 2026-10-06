# Wan2.2 LightX2V four-step preset

ZoeOS registers
[`KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket`](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket)
as `wan22_lightx2v_4step_uncensored` inside Zoe Animation Studio. This source is
a Hugging Face **bucket**, containing two LoRAs. It is not a standalone
checkpoint or a Diffusers `from_pretrained` repository.

## Select and prepare

```python
from zoe_animation import GenerationRequest, GeneratorRouter, prepare_model_plan
from zoe_animation.router import installed_profile

source = "KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket"
request = GenerationRequest(task="image_to_video", preferred_model=source)
hardware = installed_profile(["comfyui"], backend="cuda", vram_gb=24)
route = GeneratorRouter().select(request, hardware)
plan = prepare_model_plan(route.model_id, request.task, route.adapter_id)
```

Supply the host's actual installed backend inventory and hardware values.
The example illustrates routing, not a GPU-memory guarantee. `comfyui` is the
supported backend ID for this preset; the native `wan22` backend cannot load
arbitrary paired LoRAs. The preset ID is a model choice and must
not be entered as an installed adapter. Unknown models, conflicting backend
preferences and unsupported tasks are rejected. A selected preset never falls
back to an unrelated model. Requests without `preferred_model` retain existing
routing behavior.

The preparation plan is JSON-serializable and always reports
`generation_ready: false`. No model is downloaded, imported or executed by
these APIs. The registered animation skill still needs its production ChatBox
executor connected before ZoeOS can render from the main interface.

## External installation

In a configured ComfyUI installation, download the pair into `models/loras`
using a Hugging Face CLI version that supports buckets:

```bash
hf buckets sync \
  hf://buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket \
  ./models/loras --include '*.safetensors'
```

Run this from the external ComfyUI root. Both files are approximately 1.25 GB:

| File | Load onto |
| --- | --- |
| `Wan2.2_LightX2V_high_n54vv.safetensors` | High-noise Wan2.2 model |
| `Wan2.2_LightX2V_low_n54vv.safetensors` | Low-noise Wan2.2 model |

Bucket download URLs use `/buckets/<bucket-id>/resolve/<filename>` with no
revision or `main` segment. See the
[Hugging Face bucket guide](https://huggingface.co/docs/huggingface_hub/guides/buckets).
The bucket is mutable; the recorded sizes describe the files
observed on 2026-10-04, not an immutable revision or a verified local SHA-256.

Separately install compatible Wan2.2 high/low base checkpoints, a matching
UMT5 encoder and Wan VAE. The source README identifies
`Wan-AI/Wan2.2-I2V-A14B` as the base model. LoRAs do not replace those components.
Keep weights in external model caches rather than committing them to ZoeOS.
The source declares Apache-2.0 licensing.

## Workflow settings

The included I2V workflow uses these settings for the Wan branch:

| Setting | Value |
| --- | --- |
| Steps | 4 total |
| CFG | 1.0 |
| Sampler | `dpmpp_2m_sde` |
| Scheduler | `sgm_uniform` |
| High stage | Steps 0–2; add noise and return leftover noise |
| Low stage | Steps 2–4; reuse the latent, disable added noise, finalize |
| LoRA strength | 1.0 for each matching stage |

Lowering these LoRA strengths also weakens their acceleration behavior,
according to the source README. Set resolution, frame count and seed for the
actual task and hardware; this preset does not impose the sample's dimensions.

The README declares both image-to-video and text-to-video support. The included
workflow demonstrates I2V using I2V base models and an input image. Validate the
chosen initialization and conditioning separately for T2V. Neither mode has
been rendered or quality-tested by this integration.

The source workflow also includes extra LTX audio nodes and a custom text
encoder. It is a reference for the paired Wan sampling stages, not a bundled
or automatically executable ZoeOS workflow. Validate required nodes, component
pairing, hardware and a real output artifact before claiming a successful run.

Sources inspected on 2026-10-04:

- [Bucket README](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/README.md)
- [Bucket file metadata](https://huggingface.co/api/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/tree?recursive=true)
- [Included I2V workflow](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LTX-2.3_workflow/LTX-2.3_Add_Audio_WAN2.2_sunnyboxs_workflow.json)
