import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zoe_animation import GenerationRequest, GeneratorRouter, HardwareProfile, UPSTREAMS
from zoe_animation.router import installed_profile
from zoe_animation.upstream import EXCLUDED_ADAPTERS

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

assert UPSTREAMS["ltx2"].repo_url == "https://github.com/Lightricks/LTX-2.git"
assert UPSTREAMS["ltx2"].redistribution == "do_not_bundle_upstream_code_or_weights"
assert UPSTREAMS["diffusers"].repo_url == "https://github.com/huggingface/diffusers.git"

print(json.dumps({
    "animation_router_v1": "pass",
    "ltx2_external_upstream_contract": "pass",
    "hardware_aware_selection": "pass",
    "known_empty_inventory": "pass",
    "legacy_adapter_routing": "pass",
    "vram_minimum_rejection": "pass",
    "fallback_chain": "pass",
    "project_exclusions": "pass",
}, indent=2))
