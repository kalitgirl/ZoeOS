# Wan2.2 LightX2V runtime

ZoeOS connects its existing animation skill to a configured ComfyUI service.
The `wan22-lightx2v-4step-uncensored` profile uses the paired LoRAs from
KaliyaTGirl's bucket and separate high/low-noise Wan2.2 I2V-A14B checkpoints.
The source's four-step settings are applied on the two matching branches.

Attach one source image with the paperclip and ask **“Animate this image:
gentle camera movement”** for image-to-video. Ask **“Generate a video of a
sunlit landscape”** for text-to-video. A follow-up request can reuse the most
recent attached image. Attached videos and documents are available for chat
analysis; they are not treated as input to this image-to-video workflow.

Completed, validated videos appear in the ChatBox with playback and download
controls. Zoe records a real execution receipt and provenance including the
model choices, source-image hash, sampler settings and output hash. A readiness
failure, rejected workflow, backend error, timeout or invalid output never
becomes a successful render receipt. Long renders release the avatar state
lock so state and movement requests remain responsive.

## Backend setup

Open **Settings** or **Creations** in ZoeOS and select **Install video backend**
in the **Video generation** panel. ZoeOS installs its supported ComfyUI release
and isolated Python environment, verifies or downloads the two LightX2V LoRAs
(about 2.5 GB), and starts the service. Installation runs in the background;
the panel shows progress, model inventory and hardware status. **Retry
installation** repairs a failed setup, and **Repair installation** rechecks
dependencies and both LoRA hashes on an existing installation.

New installations live in `.zoeos_runtime/animation/backend/ComfyUI/`, ignored
by Git. A valid existing configured backend can also be reused. Successful
installation or an explicit **Start video backend** enables automatic startup
when ZoeOS opens, without downloading on each launch. The native app owns its
server lifetime; closing it also closes backend processes launched by that
server. An already running external ComfyUI service is left under its original
process owner's control.

Software installation and a running service do not establish Wan generation
readiness. The base checkpoints, text encoder and VAE listed below still need
to be available, with suitable hardware for their precision and offloading.
The panel reports these requirements separately from the installed LoRAs.

For command-line setup, the optional installer also prepares the supported
release and downloads the pair with recorded SHA-256 verification:

```bash
python -m Zoeanimation.install_comfyui --backend-root /path/to/ComfyUI
```

Use `--cpu` when preparing a CPU-only diagnostic installation. The installer
does not download the large base checkpoints, encoder or VAE and does not
submit a generation job. It prints the backend launch command and saves its
local URL in `.zoeos_runtime/animation/backend.json`. The in-app installer also
connects those settings to the current session without an app restart. Local settings
remain outside Git. Installing in a remote workspace does not install on a
separate personal computer.

For an existing backend, set its URL before starting ZoeOS:

```bash
export ZOEANIMATION_COMFYUI_URL="http://127.0.0.1:8188"
python run_zoeos.py
```

On the **ComfyUI machine**, install:

- Wan2.2 I2V-A14B high-noise and low-noise checkpoints in `models/diffusion_models/`.
- Both exact LightX2V LoRAs in `models/loras/`.
- A compatible UMT5-XXL encoder in `models/text_encoders/`.
- The compatible Wan2.1 VAE in `models/vae/`.

Use a GPU and memory capacity appropriate to the chosen checkpoint precision
and offloading settings. Full BF16 A14B base checkpoints total roughly 57 GB,
before the LoRAs, encoder and VAE; a small CPU workspace cannot host or render
that full stack. The runtime checks ComfyUI's advertised model/node inventory,
not filesystem paths on the ZoeOS host. Model discovery must be unambiguous.
You can explicitly select advertised names with:

```text
ZOEANIMATION_COMFYUI_HIGH_MODEL
ZOEANIMATION_COMFYUI_LOW_MODEL
ZOEANIMATION_COMFYUI_HIGH_LORA
ZOEANIMATION_COMFYUI_LOW_LORA
ZOEANIMATION_COMFYUI_TEXT_ENCODER
ZOEANIMATION_COMFYUI_VAE
```

Install FFmpeg/ffprobe on the **ZoeOS host** to validate returned H.264 MP4
files. The backend must advertise the native Wan, LoRA, sampler, decode,
CreateVideo and SaveVideo nodes. ComfyUI 0.33.1 uses a dynamic codec input;
the graph adapts to that schema and the newer dynamic format schema.

## Readiness and execution

Open the owner-session launch link and inspect:

```text
GET  /api/animation/health
GET  /api/animation/setup
POST /api/animation/setup/install  (empty JSON object)
POST /api/animation/setup/start    (empty JSON object)
POST /api/animation/generate  (prompt, attachment_ids, optional generation settings)
GET  /api/animation/artifact?artifact_id=<id>
```

The normal ChatBox uses the same executor through skill readiness and receipts.
Setup routes require the owner session and use fixed managed paths and
commands; browser-supplied installation options are rejected. Install/start
return HTTP 202 when a background task is accepted, or 409 when it cannot be
started or another setup task is active.
Health reports the missing URL, service, models, nodes or artifact validator.
An inventory-ready state means a request can be attempted; only an actual
validated render sets `render_verified: true`. The backend must still be able
to load its weights and run the GPU workflow.

The direct generation API supports `width`, `height`, `frames`, `fps`, `seed`
and `negative_prompt` within the runner's bounded limits. It resolves source
images from trusted uploaded IDs; browser-supplied filesystem paths are ignored.
`ZOEANIMATION_JOB_TIMEOUT` bounds waiting for a job. A timed-out request
retains its ComfyUI prompt ID and does not interrupt other users' queued jobs.
Its execution receipt has `status: pending`, `succeeded: false` and the prompt
ID in `result_summary`; the direct API returns HTTP 202. Chat shows the job ID
and clears the submitted prompt and attachments. Check that job in ComfyUI
before submitting another render.
