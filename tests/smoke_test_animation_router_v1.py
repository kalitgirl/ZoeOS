import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoe_animation import GenerationRequest, GeneratorRouter, HardwareProfile, UPSTREAMS
from zoe_animation.router import installed_profile, local_installed_profile
from unittest.mock import patch
from zoe_animation.upstream import EXCLUDED_ADAPTERS, FUTURE_LICENCE_RECHECK_TRIGGERS, UPSTREAM_CONFIG_PATH

router = GeneratorRouter()

hardware = HardwareProfile(
    backend="cuda",
    vram_gb=24,
    ram_gb=64,
    bf16=True,
    fp16=True,
    installed_adapters=frozenset({"ltx2", "wan22", "cogvideox", "comfyui", "liveportrait", "diffusers", "hunyuanvideo"}),
)

assert router.select(GenerationRequest(task="portrait_animation"), hardware).adapter_id == "comfyui"
assert router.select(GenerationRequest(task="image_to_video", audio=True), hardware).adapter_id == "wan22"
assert router.select(GenerationRequest(task="image_to_video", quality="high"), hardware).adapter_id == "wan22"
assert router.select(GenerationRequest(task="text_to_video", custom_workflow=True), hardware).adapter_id == "comfyui"
cogvideox_preference_fallback = router.select(
    GenerationRequest(task="image_to_video", preferred_adapter="cogvideox"), hardware
)
assert cogvideox_preference_fallback.adapter_id != "cogvideox", "CogVideoX unexpectedly routed for private personal use without clear model permission"

chain = router.fallback_chain(GenerationRequest(task="image_to_video"), hardware)
assert chain[0] == "wan22"
assert "hunyuanvideo" not in chain
assert "wav2lip" not in chain
assert set(EXCLUDED_ADAPTERS) == {"hunyuanvideo", "wav2lip"}

# Tencent's current HunyuanVideo licence excludes the UK, so the backend remains
# unavailable even if a legacy caller supplies the old territory acknowledgement.
hunyuan = UPSTREAMS["hunyuanvideo"]
assert hunyuan.repo_url == "https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5.git"
assert hunyuan.recommended_model_family == "HunyuanVideo-1.5"
assert hunyuan.local_personal_enabled is False
assert hunyuan.uk_personal_use_compatible is False
assert hunyuan.requires_territory_confirmation is False
assert "United Kingdom" in hunyuan.territory_summary
assert EXCLUDED_ADAPTERS["hunyuanvideo"] == "uk_territory_excluded_by_current_license"

hunyuan_only = installed_profile(["hunyuanvideo"], backend="cuda", vram_gb=24)
for request in (
    GenerationRequest(task="text_to_video", preferred_adapter="hunyuanvideo"),
    GenerationRequest(
        task="text_to_video",
        preferred_adapter="hunyuanvideo",
        territory_override_confirmed=True,
    ),
):
    try:
        router.select(request, hunyuan_only)
    except RuntimeError:
        pass
    else:
        raise AssertionError("UK-excluded Hunyuan backend unexpectedly remained routable")

# A known-empty install inventory must not silently behave as "unknown".
known_empty = installed_profile([], backend="cuda", vram_gb=24)
try:
    router.select(GenerationRequest(task="image_to_video"), known_empty)
except RuntimeError:
    pass
else:
    raise AssertionError("known-empty inventory unexpectedly selected a backend")

# Legacy compatibility paths remain reachable when they are the only installed backends.
legacy_ltx = installed_profile(["ltx_video"], backend="cuda", vram_gb=12)
assert router.select(GenerationRequest(task="image_to_video"), legacy_ltx).adapter_id == "ltx_video"
legacy_wan = installed_profile(["wan21"], backend="cuda", vram_gb=16)
assert router.select(GenerationRequest(task="text_to_video"), legacy_wan).adapter_id == "wan21"

# Positive VRAM values below an adapter minimum reject the adapter rather than merely lowering its score.
low_vram = installed_profile(["ltx2", "wan22", "comfyui"], backend="cuda", vram_gb=4)
assert router.select(GenerationRequest(task="image_to_video"), low_vram).adapter_id == "comfyui"
too_low = installed_profile(["ltx2", "wan22"], backend="cuda", vram_gb=3)
try:
    router.select(GenerationRequest(task="image_to_video"), too_low)
except RuntimeError:
    pass
else:
    raise AssertionError("VRAM-incompatible adapters unexpectedly remained routable")

# Explicit generation host must not be confused with the UI host.
intel = installed_profile(["diffusers", "comfyui"], generation_host_system="Darwin", generation_host_machine="x86_64")
request = GenerationRequest(task="image_to_video", preferred_adapter="diffusers")
assert router.select(request, intel).adapter_id == "comfyui"
remote = installed_profile(["diffusers"], backend="cuda", vram_gb=24, generation_host_system="Linux", generation_host_machine="x86_64")
assert router.select(request, remote).adapter_id == "diffusers"
unknown = installed_profile(["diffusers"])
assert router.select(request, unknown).adapter_id == "diffusers"
intel_only = installed_profile(["diffusers"], generation_host_system="Darwin", generation_host_machine="x86_64")
assert router.fallback_chain(request, intel_only) == ()

# Local factory reads the executing host, not the UI or a remote GPU.
with patch("platform.system", return_value="Darwin"), patch("platform.machine", return_value="x86_64"):
    local_intel = local_installed_profile(["diffusers", "comfyui"])
assert local_intel.generation_host_system == "Darwin"
assert local_intel.generation_host_machine == "x86_64"
assert router.select(request, local_intel).adapter_id == "comfyui"
try:
    local_installed_profile(["diffusers"], generation_host_system="Linux")
except ValueError:
    pass
else:
    raise AssertionError("Local factory unexpectedly accepted an explicit remote host")

# Routine compatibility updates live under the isolated Zoeanimation module boundary.
assert UPSTREAM_CONFIG_PATH == ROOT / "Zoeanimation" / "config" / "upstreams.json"
assert UPSTREAM_CONFIG_PATH.is_file()
registry = json.loads(UPSTREAM_CONFIG_PATH.read_text(encoding="utf-8"))
assert registry["schema_version"] == 2
assert registry["upstreams"]["ltx2"]["recommended_model_family"] == "LTX-2.5"
assert registry["upstreams"]["hunyuanvideo"]["local_personal_enabled"] is False
assert registry["excluded_adapters"]["hunyuanvideo"] == "uk_territory_excluded_by_current_license"

# Current upstream compatibility policy. Third-party code and weights stay external to ZoeOS.
ltx2 = UPSTREAMS["ltx2"]
assert ltx2.repo_url == "https://github.com/Lightricks/LTX-2.git"
assert ltx2.redistribution == "do_not_bundle_upstream_code_or_weights"
assert ltx2.recommended_version == "1.6.1"
assert ltx2.recommended_model_family == "LTX-2.5"
assert "torch~=2.7" in ltx2.dependency_constraints
assert "transformers>=5.8.0,<5.15" in ltx2.dependency_constraints
assert ltx2.local_personal_enabled is False
assert ltx2.uk_personal_use_compatible is False
assert "Attachment A" in ltx2.notes and "§20" in ltx2.notes
assert "private, local, non-distributed" in ltx2.notes
assert "2026-10-29" in ltx2.notes and "watermark" in ltx2.notes
assert ltx2.licence_recheck_triggers == FUTURE_LICENCE_RECHECK_TRIGGERS

comfyui = UPSTREAMS["comfyui"]
assert comfyui.repo_url == "https://github.com/Comfy-Org/ComfyUI.git"
assert comfyui.recommended_version == "0.33.1"
assert "torch>=2.7" in comfyui.dependency_constraints
assert "v0.44.0" in comfyui.notes and "v0.44.2" in comfyui.notes

# Track canonical upstream repository moves without changing adapter IDs.
cogvideox = UPSTREAMS["cogvideox"]
assert cogvideox.repo_url == "https://github.com/zai-org/CogVideo.git"
assert cogvideox.local_personal_enabled is False
assert cogvideox.uk_personal_use_compatible is False
assert "CogVideoX-2B" in cogvideox.notes and "Apache-2.0" in cogvideox.notes
assert "CogVideoX-5B" in cogvideox.notes and "academic research" in cogvideox.notes and "private hobby" in cogvideox.notes
liveportrait = UPSTREAMS["liveportrait"]
assert liveportrait.repo_url == "https://github.com/KlingAIResearch/LivePortrait.git"
assert "InsightFace" in liveportrait.notes
assert "non-commercial research" in liveportrait.notes
assert "UK territorial exclusion" in liveportrait.notes
assert liveportrait.local_personal_enabled is False
assert liveportrait.uk_personal_use_compatible is False
liveportrait_preference_fallback = router.select(
    GenerationRequest(task="portrait_animation", preferred_adapter="liveportrait"), hardware
)
assert liveportrait_preference_fallback.adapter_id == "comfyui", "LivePortrait must fall back to ComfyUI while its detector weights are conditional"

diffusers = UPSTREAMS["diffusers"]
assert diffusers.repo_url == "https://github.com/huggingface/diffusers.git"
assert diffusers.recommended_version == "0.42.1"
assert "trust_remote_code bypass" in diffusers.notes

wan_animate_2 = UPSTREAMS["wan_animate_2"]
assert wan_animate_2.repo_url == "https://github.com/Wan-Video/Wan-Animate-2.git"
assert wan_animate_2.redistribution == "do_not_bundle_upstream_code_or_weights"
assert wan_animate_2.local_personal_enabled is True
assert wan_animate_2.uk_personal_use_compatible is True
assert wan_animate_2.requires_territory_confirmation is False
assert wan_animate_2.recommended_model_family == "Wan2.2-Animate-2-14B"
assert set(wan_animate_2.licence_recheck_triggers) == set(FUTURE_LICENCE_RECHECK_TRIGGERS)

assert EXCLUDED_ADAPTERS["wav2lip"] == "excluded_until_public_license_changes_for_project_integration"

print(json.dumps({
    "animation_router_v1": "pass",
    "portrait_animation_comfyui_fallback": "pass",
    "liveportrait_personal_use_fallback": "pass",
    "zoeanimation_module_boundary": "pass",
    "isolated_upstream_registry": "pass",
    "hunyuan_uk_exclusion": "pass",
    "legacy_hunyuan_override_blocked": "pass",
    "ltx2_external_upstream_contract": "pass",
    "ltx2_161_conditional_policy": "pass",
    "comfyui_0331_hold_with_0440_review": "pass",
    "canonical_upstream_urls": "pass",
    "cogvideox_model_variant_license_split": "pass",
    "diffusers_0421_security_policy": "pass",
    "wan_animate_2_upstream_policy": "pass",
    "hardware_aware_selection": "pass",
    "known_empty_inventory": "pass",
    "legacy_adapter_routing": "pass",
    "vram_minimum_rejection": "pass",
    "fallback_chain": "pass",
    "project_exclusions": "pass",
}, indent=2))
