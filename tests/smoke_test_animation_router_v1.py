import json

from zoe_animation import GenerationRequest, GeneratorRouter, HardwareProfile, UPSTREAMS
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

assert UPSTREAMS["ltx2"].repo_url == "https://github.com/Lightricks/LTX-2.git"
assert UPSTREAMS["ltx2"].redistribution == "do_not_bundle_upstream_code_or_weights"
assert UPSTREAMS["diffusers"].repo_url == "https://github.com/huggingface/diffusers.git"

print(json.dumps({
    "animation_router_v1": "pass",
    "ltx2_external_upstream_contract": "pass",
    "hardware_aware_selection": "pass",
    "fallback_chain": "pass",
    "project_exclusions": "pass",
}, indent=2))
