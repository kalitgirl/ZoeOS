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
    recommended_version: str | None = None
    recommended_model_family: str | None = None
    dependency_constraints: tuple[str, ...] = ()
    uk_personal_use_compatible: bool = True
    licence_recheck_triggers: tuple[str, ...] = ()
    notes: str = ""


FUTURE_LICENCE_RECHECK_TRIGGERS = (
    "distribution",
    "public_release",
    "paid_use",
    "saas",
    "zoeos_distribution",
)


UPSTREAMS: dict[str, UpstreamSpec] = {
    "ltx2": UpstreamSpec(
        adapter_id="ltx2",
        name="LTX-2",
        repo_url="https://github.com/Lightricks/LTX-2.git",
        install_mode="external_clone_or_upstream_download",
        redistribution="do_not_bundle_upstream_code_or_weights",
        recommended_version="1.2.0",
        recommended_model_family="LTX-2.5",
        dependency_constraints=("torch~=2.7", "transformers>=5.8.0,<5.15"),
        uk_personal_use_compatible=True,
        licence_recheck_triggers=FUTURE_LICENCE_RECHECK_TRIGGERS,
        notes=(
            "Preferred Lightricks backend. Zoe should use the official upstream repository and model downloads in place. "
            "LTX-2 1.2.0 adds LTX-2.5 support; every LTX-2.5 pipeline must use the matching LTX-tuned Gemma 4 encoder rather than stock Gemma 4."
        ),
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
        repo_url="https://github.com/Comfy-Org/ComfyUI.git",
        install_mode="external_clone_or_existing_local_install",
        redistribution="do_not_vendor_by_default",
        recommended_version="0.33.1",
        dependency_constraints=("torch>=2.7",),
        notes=(
            "Use as a local workflow execution backend and keep workflows adapter-neutral where possible. "
            "Target the latest official stable 0.33.1 release until a newer official release is regression-tested."
        ),
    ),
    "diffusers": UpstreamSpec(
        adapter_id="diffusers",
        name="Hugging Face Diffusers",
        repo_url="https://github.com/huggingface/diffusers.git",
        install_mode="python_environment_dependency",
        redistribution="dependency_only",
        recommended_version="0.40.0",
        notes=(
            "Compatibility target is 0.40.x. Diffusers 0.40.0 adds official LTX-2.5 and Wan-Animate-2 support; "
            "pin to 0.40.0 until Zoe's local video regression suite validates a newer release."
        ),
    ),
}

# Explicit project exclusions. They remain visible here so an adapter cannot be
# accidentally enabled simply by being installed on the host machine.
EXCLUDED_ADAPTERS = {
    "hunyuanvideo": "uk_territory_excluded_by_current_license",
    "wav2lip": "excluded_until_public_license_changes_for_project_integration",
}
