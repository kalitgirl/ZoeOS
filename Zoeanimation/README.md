# Zoeanimation

`Zoeanimation/` is the isolated update boundary for **Zoe Animation Studio, a sub-skill of ZoeOS**.

It is not a standalone application, service, or separate product. ZoeOS remains the parent system, keeps the single primary ChatBox/user surface, and invokes Zoe Animation Studio through the registered animation skill contract.

## Purpose

Animation backends, compatibility policy, adapter notes, model/update metadata, and animation-specific changelogs live here so routine Zoe Animation Studio updates do not require edits to ZoeOS core orchestration code.

ZoeOS keeps a small stable bridge in `zoe_animation/` and the registered sub-skill manifest in `skills/animation/manifest.json`. Those bridge files should change only when the sub-skill interface contract itself changes.

## Layout

- `config/upstreams.json` — current upstream repositories, tested/recommended versions, dependency constraints, UK/personal-use compatibility flags, and explicit exclusions.
- `config/model_presets.json` — named model sources, paired weights and inference settings, separate from backend installation.
- `model_presets.py` — read-only model lookup and preparation plans.
- `upstream.py` — upstream policy implementation, re-exported by the stable bridge.
- `config/model_profiles.json` — external model/LoRA sources, paired assets and recorded workflow settings.
- `model_profiles.py` — offline model catalog and local paired-file diagnostics.
- `adapters/` — adapter-specific implementation notes and, as executors are added, their self-contained code/configuration.
- `updates/CHANGELOG.md` — chronological Zoe Animation Studio update record.
- `UPDATE_INDEX.json` — machine-readable pointer to the current animation sub-skill state.

## Update rule

For an ordinary generator/model/version refresh, update files under `Zoeanimation/` first. Avoid touching ZoeOS core unless the stable Zoe Animation sub-skill interface has to change.

Third-party code and model weights are not vendored into this folder by default. Adapters should use official upstream repositories/downloads externally and record compatibility here.

## Wan2.2 LightX2V four-step LoRAs

ZoeOS provides **Install video backend**, **Start video backend** and
**Repair installation** in Settings and Creations. Its managed installer and
process lifecycle keep ComfyUI dependencies and downloaded LoRAs in local
runtime storage and report model/hardware readiness separately. See the
[in-app setup and runtime guide](../docs/WAN_RUNTIME.md).

The owner's Hugging Face bucket
`KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket` contains paired
high/low-noise LoRAs for Wan2.2. The preset
`wan22_lightx2v_4step_uncensored` supports explicit model selection and
preparation plans through the animation bridge. Select it by its short ID or
exact bucket ID. It routes through ComfyUI; the native Wan2.2 backend does not
support loading the paired weights.

The profile `wan22-lightx2v-4step-uncensored` catalogs the same external assets
and recorded workflow settings. List profiles with
`python -m Zoeanimation.model_profiles --list` and check your local pair with
`python -m Zoeanimation.model_profiles wan22-lightx2v-4step-uncensored --models-root /path/to/ComfyUI/models`.
See [setup instructions and execution limits](adapters/wan22/README.md).

Preparation and local file checks do not download, load or render a model;
existing unpinned backend choices remain unchanged.

The [Wan runtime bridge](../docs/WAN_RUNTIME.md) provides an actual configurable
ComfyUI executor, source-image upload, native paired-LoRA workflow and validated
MP4 artifacts through the existing ChatBox. Use its health report to distinguish
missing dependencies from a ready inventory; real render success requires a
validated backend output.

## Read-only dependency preflight

`preflight.py` is an internal diagnostic API for the animation sub-skill, not a second application or ChatBox. It checks the Python environment in which it runs. It does not inspect another computer, import a generator, install packages, download weights, change settings or submit jobs.

Initial probes cover LTX-2 (`ltx-core` and `ltx-pipelines`), Diffusers and ComfyUI. Version targets and primary constraints come from `config/upstreams.json`; `config/preflight_profiles.json` contains only probe mappings and additional presence checks. Routine target updates remain data-only changes within this folder.

Use the intended backend's Python interpreter. Install the small diagnostic dependency in that environment, not globally into ZoeOS core:

```bash
python -m pip install -r Zoeanimation/requirements-preflight.txt
python -m Zoeanimation.preflight ltx2
python -m Zoeanimation.preflight diffusers
python -m Zoeanimation.preflight comfyui --source-root /path/to/ComfyUI
```

An absolute path to `Zoeanimation/preflight.py` also works from another directory. For ComfyUI the selected directory and interpreter must correspond to the same installation; this checker cannot prove that relationship. It parses `comfyui_version.py` as a literal version declaration without executing it.

For a future host-side integration:

```python
from Zoeanimation.preflight import inspect_environment
report = inspect_environment("ltx2")
diagnostic = report.to_dict()
```

Reports distinguish `passed`, `needs_setup`, `needs_validation` and `blocked`. `passed` and exit code 0 mean only that the recorded version checks passed. They never authorize generation: `generation_ready` stays false. GPU/driver/VRAM support, transitive/optional dependencies, source provenance, installed weights, matching checkpoint/text-encoder pairs, ComfyUI nodes and real execution remain unverified. Backends without a probe return `needs_validation`, not success. Nonmatching upstream versions are not silently promoted or automatically downgraded.

The existing registry exclusions remain effective. Invalid policy, duplicate JSON keys and non-boolean policy flags fail closed. A report contains policy-file SHA-256 digests for traceability; these are not signatures, licence certification or proof of a tested model. Injected test inventories are labelled separately from actual interpreter observations.

Run the deterministic suite with:

```bash
python -m unittest discover -s Zoeanimation/tests -p 'test_*.py' -v
```

A separate GitHub validation workflow also runs the existing animation router smoke test. No ZoeOS core code or stable bridge changes are required for this diagnostic step.

### Probe sources

- Python `importlib.metadata.version`: https://docs.python.org/3/library/importlib.metadata.html
- PyPA `SpecifierSet` and version parsing: https://packaging.pypa.io/en/stable/specifiers.html
- LTX distribution names and torchvision/torchaudio dependencies: official `Lightricks/LTX-2` package metadata, `ltx-core` blob `8254e7e0161aed15eb762d81912c20d064caa662` and `ltx-pipelines` blob `d9e2f759a91eaa5b7b323282d00412416da17784`, inspected for this implementation. This step does not promote new upstream versions.
- ComfyUI literal declaration: official `Comfy-Org/ComfyUI`, `v0.33.1/comfyui_version.py`, blob `831b8e8ce024dbcc94ebf80ccf4811969971194d`.
- PyPA packaging is installed as a separate dependency under its upstream Apache-2.0/BSD-2-Clause dual licence, not copied into this folder: https://github.com/pypa/packaging/blob/main/LICENSE
