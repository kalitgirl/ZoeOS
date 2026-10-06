# Wan2.2 LightX2V four-step LoRAs

Zoe Animation Studio records the paired LoRA set from
[KaliyaTGirl's Hugging Face bucket](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket)
through two APIs: the `wan22_lightx2v_4step_uncensored` preset provides
model-aware routing and preparation plans; the
`wan22-lightx2v-4step-uncensored` profile catalogs assets and checks local file
presence. The set belongs to the Wan2.2 model family and uses ComfyUI for
execution. The native `wan22` backend cannot load arbitrary paired LoRAs.

This is a Hugging Face **bucket**, containing two LoRAs, rather than a
standalone checkpoint or a Diffusers `from_pretrained` repository. It requires
separate high/low-noise Wan2.2 base models, a compatible UMT5 encoder and Wan2.1
VAE. The source README identifies `Wan-AI/Wan2.2-I2V-A14B` as its base model and
declares Apache-2.0 licensing. LoRAs do not replace those components.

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
The example illustrates routing, not a GPU-memory guarantee. Use `comfyui` as
the installed adapter for this preset. The preset ID is a model choice and
must not be entered as an installed adapter. Unknown models, conflicting
backend preferences and unsupported tasks are rejected. A selected preset
never falls back to an unrelated model. Requests without `preferred_model`
retain existing routing behavior.

The preparation plan is JSON-serializable and always reports
`generation_ready: false`. It describes external setup and validation without
downloading, importing or executing a model.

## External installation and local checks

Download these two files into your existing ComfyUI `models/loras/` directory:

| Stage | File | Bytes | Download |
| --- | --- | ---: | --- |
| High noise | `Wan2.2_LightX2V_high_n54vv.safetensors` | 1,245,752,600 | [High](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LightX2V_high_n54vv.safetensors) |
| Low noise | `Wan2.2_LightX2V_low_n54vv.safetensors` | 1,245,752,600 | [Low](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LightX2V_low_n54vv.safetensors) |

With a Hugging Face CLI version that supports buckets, run from your external
ComfyUI root:

```bash
hf buckets sync \
  hf://buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket \
  ./models/loras --include '*.safetensors'
```

The pair is approximately 2.49 GB, excluding base models. Bucket URLs use
`/buckets/<owner>/<bucket>/resolve/<filename>` without a `/main` revision;
this identifier cannot be passed to `snapshot_download` as a model repository.
See the [Hugging Face bucket guide](https://huggingface.co/docs/huggingface_hub/guides/buckets).
The profile catalog records source-reported SHA-256 values and bucket Xet
identities. Xet hashes are distinct from whole-file SHA-256 checksums. Bucket
contents can change; the profile's recorded sizes and hashes describe the
files inspected on 2026-10-06. The preset manifest records names and sizes
without cryptographic checksums. Neither API hashes your local files.

From the ZoeOS checkout, point the diagnostic at the **models directory**:

```bash
export ZOEANIMATION_COMFYUI_MODELS_PATH="/path/to/ComfyUI/models"
python -m Zoeanimation.model_profiles --list
python -m Zoeanimation.model_profiles wan22-lightx2v-4step-uncensored
```

You can pass `--models-root /path/to/ComfyUI/models` instead of setting the
environment variable. The diagnostic reads only the catalog and local file
metadata. A missing, incomplete or misnamed LoRA returns `needs_setup` (exit 2).
Both recorded filenames and sizes return `needs_validation` (exit 3), with
`local_pair_present: true` and `generation_ready: false`. Neither file-size
checks nor a successful dependency preflight validate the weights or a render.
The checker does not download, hash, import or execute a model.

## Four-step ComfyUI settings

Use `LoraLoaderModelOnly` separately on each matching base-model branch at
strength **1.0**. Do not attach both LoRAs to the same branch.

| Setting | High-noise stage | Low-noise stage |
| --- | --- | --- |
| Total steps | 4 | 4 |
| Start / end step | 0 / 2 | 2 / 4 |
| CFG | 1.0 | 1.0 |
| Sampler | `dpmpp_2m_sde` | `dpmpp_2m_sde` |
| Scheduler | `sgm_uniform` | `sgm_uniform` |
| Add noise | Enable | Disable |
| Return with leftover noise | Enable | Disable |

Pass the high-noise sampler's latent output into the low-noise sampler, then
decode with the compatible VAE. Lowering these LoRA strengths also weakens
their acceleration behavior, according to the source README. Set resolution,
frame count and seed for the actual task and hardware; this preset does not
impose the sample's dimensions.

The README declares both image-to-video and text-to-video support. The included
workflow demonstrates I2V using I2V base models and an input image. Select and
validate appropriate T2V base models, initialization and conditioning
separately. Neither task has been rendered or quality-tested in ZoeOS as part
of this integration.

These settings are recorded from the bucket's
[workflow](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LTX-2.3_workflow/LTX-2.3_Add_Audio_WAN2.2_sunnyboxs_workflow.json).
Its unrelated LTX/audio stages and custom text encoder are outside the preset;
neither that workflow nor its example media is bundled. Validate required
nodes, component pairing, dependencies, GPU and a real output artifact in the
actual backend environment.

## ZoeOS integration boundary

Model lookup and preparation are available through `zoe_animation.get_model_preset`
and `prepare_model_plan`. The profile is available to host code through
`Zoeanimation.model_profiles.list_profiles`, `get_profile` and `inspect_profile`.
Its family is `wan22` and its recorded execution backend is `comfyui`.
Registration does not add a new router backend or mark an adapter installed.
Existing backend rankings remain unchanged for requests without a model
preference. The [ComfyUI runtime bridge](../../../docs/WAN_RUNTIME.md) connects
the animation skill to the ChatBox, with readiness gates and validated video
artifacts. A registered profile, preparation plan or available LoRA pair does
not establish backend readiness. Model weights remain in external caches and
your ComfyUI installation.

Sources:

- [Bucket README](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/README.md)
- [Bucket file metadata](https://huggingface.co/api/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/tree?recursive=true)
- [Included I2V workflow](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LTX-2.3_workflow/LTX-2.3_Add_Audio_WAN2.2_sunnyboxs_workflow.json)
