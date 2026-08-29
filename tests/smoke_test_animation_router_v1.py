import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoe_animation import GenerationRequest, GeneratorRouter, HardwareProfile, UPSTREAMS
from zoe_animation.router import installed_profile
from zoe_animation.upstream import EXCLUDED_ADAPTERS, FUTURE_LICENCE_RECHECK_TRIGGERS, UPSTREAM_CONFIG_PATH

router = GeneratorRouter()

hardware = HardwareProfile(
    backend="cuda",
    vram_gb=24,
    ram_gb=64,
    bf16=True,
    fp16=True,
    installed_adapters=frozenset({"ltx2", "wan22", "cogvideox", "comfyui", "liveportrait", "diffusers"}),
)

assert router.select(GenerationRequest(task="portrait_animation"), hardware).adapter_id == "liveportrait"
assert router.select(GenerationRequest(task="image_to_video", audio=True), hardware).adapter_id == "ltx2"
assert router.select(GenerationRequest(task="image_to_video", quality="high"), hardware).adapter_id == "wan22"
assert router.select(GenerationRequest(task="text_to_video", custom_workflow=True), hardware).adapter_id == "comfyui"
assert router.select(GenerationRequest(task="image_to_video", preferred_adapter="cogvideox"), hardware).adapter_id == "cogvideox"

chain = router.fallback_chain(GenerationRequest(task="image_to_video"), hardware)
assert chain[0] in {"ltx2", "wan22"}
assert "hunyuanvideo" not in chain
assert "wav2lip" not in chain
assert set(EXCLUDED_ADAPTERS) == {"hunyuanvideo", "wav2lip"}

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

# Routine compatibility updates now live under the isolated Zoeanimation module boundary.
assert UPSTREAM_CONFIG_PATH == ROOT / "Zoeanimation" / "config" / "upstreams.json"
assert UPSTREAM_CONFIG_PATH.is_file()
registry = json.loads(UPSTREAM_CONFIG_PATH.read_text(encoding="utf-8"))
assert registry["schema_version"] == 1
assert registry["upstreams"]["ltx2"]["recommended_model_family"] == "LTX-2.5"

# Current upstream compatibility policy. Third-party code and weights stay external to ZoeOS.
ltx2 = UPSTREAMS["ltx2"]
assert ltx2.repo_url == "https://github.com/Lightricks/LTX-2.git"
assert ltx2.redistribution == "do_not_bundle_upstream_code_or_weights"
assert ltx2.recommended_version == "1.2.0"
assert ltx2.recommended_model_family == "LTX-2.5"
assert "torch~=2.7" in ltx2.dependency_constraints
assert "transformers>=5.8.0,<5.15" in ltx2.dependency_constraints
assert ltx2.uk_personal_use_compatible is True
assert ltx2.licence_recheck_triggers == FUTURE_LICENCE_RECHECK_TRIGGERS

comfyui = UPSTREAMS["comfyui"]
assert comfyui.repo_url == "https://github.com/Comfy-Org/ComfyUI.git"
assert comfyui.recommended_version == "0.33.1"
assert "torch>=2.7" in comfyui.dependency_constraints

diffusers = UPSTREAMS["diffusers"]
assert diffusers.repo_url == "https://github.com/huggingface/diffusers.git"
assert diffusers.recommended_version == "0.40.0"

assert EXCLUDED_ADAPTERS["hunyuanvideo"] == "uk_territory_excluded_by_current_license"
assert EXCLUDED_ADAPTERS["wav2lip"] == "excluded_until_public_license_changes_for_project_integration"

print(json.dumps({
    "animation_router_v1": "pass",
    "zoeanimation_module_boundary": "pass",
    "isolated_upstream_registry": "pass",
    "ltx2_external_upstream_contract": "pass",
    "ltx2_25_compatibility_policy": "pass",
    "comfyui_0331_policy": "pass",
    "diffusers_0400_policy": "pass",
    "hardware_aware_selection": "pass",
    "known_empty_inventory": "pass",
    "legacy_adapter_routing": "pass",
    "vram_minimum_rejection": "pass",
    "fallback_chain": "pass",
    "project_exclusions": "pass",
}, indent=2))
