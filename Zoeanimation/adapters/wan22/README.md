# Wan2.2 LightX2V four-step profile

Zoe Animation Studio registers
`wan22-lightx2v-4step-uncensored` from
[KaliyaTGirl's Hugging Face bucket](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket).
This is a paired LoRA set for the existing Wan2.2 backend, with a ComfyUI
configuration. It requires separate high/low-noise Wan2.2 I2V-A14B base models,
a compatible UMT5 encoder and Wan2.1 VAE. The bucket README declares support
for image-to-video and text-to-video. These tasks have not been rendered in
ZoeOS as part of this integration.

## Local setup

Download these two files into your existing ComfyUI `models/loras/` directory:

| Stage | File | Bytes | Download |
| --- | --- | ---: | --- |
| High noise | `Wan2.2_LightX2V_high_n54vv.safetensors` | 1,245,752,600 | [High](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LightX2V_high_n54vv.safetensors) |
| Low noise | `Wan2.2_LightX2V_low_n54vv.safetensors` | 1,245,752,600 | [Low](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LightX2V_low_n54vv.safetensors) |

The pair is approximately 2.49 GB, excluding base models. Bucket URLs use
`/buckets/<owner>/<bucket>/resolve/<filename>` without a `/main` revision;
this identifier cannot be passed to `snapshot_download` as a model repository.
The catalog records source-reported SHA-256 values and bucket Xet identities.
Xet hashes are distinct from whole-file SHA-256 checksums. Bucket contents can
change; the recorded sizes and hashes describe the files inspected on 2026-10-06.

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
decode with the compatible VAE. These settings are recorded from the bucket's
[workflow](https://huggingface.co/buckets/KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket/resolve/Wan2.2_LTX-2.3_workflow/LTX-2.3_Add_Audio_WAN2.2_sunnyboxs_workflow.json).
Its unrelated LTX/audio stages are outside this profile; neither that workflow
nor its example media is bundled. Validate the chosen workflow, dependencies,
base checkpoints, encoder, GPU and output in the actual backend environment.

## ZoeOS integration boundary

The profile is available to host code through
`Zoeanimation.model_profiles.list_profiles`, `get_profile` and `inspect_profile`.
Its family is `wan22` and its recorded execution backend is `comfyui`.
It does not add a new router backend or change existing backend rankings.
The [ComfyUI runtime bridge](../../../docs/WAN_RUNTIME.md) now connects the
animation skill to the ChatBox, with readiness gates and validated video
artifacts. A registered profile or an available LoRA pair does not establish
backend readiness. Model weights remain in your external ComfyUI installation.
