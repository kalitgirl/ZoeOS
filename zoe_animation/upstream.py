from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UpstreamSpec:
    adapter_id: str
    name: str
    repo_url: str
    install_mode: str
    redistribution: str
    local_personal_enabled: bool = True
    notes: str = ""


UPSTREAMS: dict[str, UpstreamSpec] = {
    "ltx2": UpstreamSpec(
        adapter_id="ltx2",
        name="LTX-2",
        repo_url="https://github.com/Lightricks/LTX-2.git",
        install_mode="external_clone_or_upstream_download",
        redistribution="do_not_bundle_upstream_code_or_weights",
        notes="Preferred Lightricks backend. Zoe should use the official upstream repository and model downloads in place.",
    ),
    "ltx_video": UpstreamSpec(
        adapter_id="ltx_video",
        name="LTX-Video legacy",
        repo_url="https://github.com/Lightricks/LTX-Video.git",
        install_mode="external_clone_or_upstream_download",
        redistribution="do_not_bundle_weights",
        notes="Legacy compatibility path for older LTX-Video checkpoints.",
    ),
    "wan22": UpstreamSpec(
        adapter_id="wan22",
        name="Wan2.2",
        repo_url="https://github.com/Wan-Video/Wan2.2.git",
        install_mode="external_clone_or_upstream_download",
        redistribution="upstream_managed",
    ),
    "wan21": UpstreamSpec(
        adapter_id="wan21",
        name="Wan2.1",
        repo_url="https://github.com/Wan-Video/Wan2.1.git",
        install_mode="external_clone_or_upstream_download",
        redistribution="upstream_managed",
    ),
    "cogvideox": UpstreamSpec(
        adapter_id="cogvideox",
        name="CogVideoX",
        repo_url="https://github.com/THUDM/CogVideo.git",
        install_mode="external_clone_or_upstream_download",
        redistribution="upstream_managed",
    ),
    "liveportrait": UpstreamSpec(
        adapter_id="liveportrait",
        name="LivePortrait",
        repo_url="https://github.com/KwaiVGI/LivePortrait.git",
        install_mode="external_clone_or_upstream_download",
        redistribution="upstream_managed",
        notes="Portrait animation backend. Keep its model/dependency terms separate from ZoeOS itself.",
    ),
    "comfyui": UpstreamSpec(
        adapter_id="comfyui",
        name="ComfyUI",
        repo_url="https://github.com/comfyanonymous/ComfyUI.git",
        install_mode="external_clone_or_existing_local_install",
        redistribution="do_not_vendor_by_default",
        notes="Use as a local workflow execution backend and keep workflows adapter-neutral where possible.",
    ),
    "diffusers": UpstreamSpec(
        adapter_id="diffusers",
        name="Hugging Face Diffusers",
        repo_url="https://github.com/huggingface/diffusers.git",
        install_mode="python_environment_dependency",
        redistribution="dependency_only",
        notes="Compatibility target is the current tested 0.39.x line; pin only after local regression testing.",
    ),
}

# Explicit project exclusions. They remain visible here so an adapter cannot be
# accidentally enabled simply by being installed on the host machine.
EXCLUDED_ADAPTERS = {
    "hunyuanvideo": "disabled_for_zoe_project",
    "wav2lip": "not_integrated_under_current_project_rule",
}
