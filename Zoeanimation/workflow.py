"""Native ComfyUI graph for the registered Wan2.2 LightX2V LoRA pair.

Sampler stages follow the bucket workflow nodes 445/453 and 523/524. The
A14B family uses ``WanImageToVideo`` (16-channel Wan2.1 VAE), rather than the
48-channel ``Wan22ImageToVideoLatent`` intended for the separate 5B model.
"""
from __future__ import annotations

from typing import Any

PROFILE_ID = "wan22-lightx2v-4step-uncensored"
SOURCE_BUCKET = "KaliyaTGirl/Wan2.2_LightX2V_4Step_Uncensored-bucket"
LORA_FILENAMES = {
    "high_lora": "Wan2.2_LightX2V_high_n54vv.safetensors",
    "low_lora": "Wan2.2_LightX2V_low_n54vv.safetensors",
}
REQUIRED_NODES = (
    "UNETLoader", "LoraLoaderModelOnly", "CLIPLoader", "CLIPTextEncode",
    "VAELoader", "WanImageToVideo", "KSamplerAdvanced", "VAEDecode",
    "CreateVideo", "SaveVideo",
)


def input_spec(nodes: dict[str, Any], node: str, key: str) -> list[Any]:
    for group in ("required", "optional"):
        value = nodes.get(node, {}).get("input", {}).get(group, {}).get(key)
        if isinstance(value, (list, tuple)):
            return list(value)
    return []


def choices(nodes: dict[str, Any], node: str, key: str) -> list[str]:
    spec = input_spec(nodes, node, key)
    if spec and isinstance(spec[0], list):
        return [item for item in spec[0] if isinstance(item, str)]
    if len(spec) > 1 and spec[0] == "COMBO" and isinstance(spec[1], dict):
        return [item for item in spec[1].get("options", []) if isinstance(item, str)]
    if len(spec) > 1 and spec[0] == "COMFY_DYNAMICCOMBO_V3" and isinstance(spec[1], dict):
        return [item["key"] for item in spec[1].get("options", [])
                if isinstance(item, dict) and isinstance(item.get("key"), str)]
    return []


def build_workflow(request: dict[str, Any], models: dict[str, str],
                   nodes: dict[str, Any], output_prefix: str,
                   uploaded_image: str | None = None) -> dict[str, Any]:
    """Build API-format nodes using only native ComfyUI node contracts."""
    def node(class_type: str, **inputs: Any) -> dict[str, Any]:
        return {"class_type": class_type, "inputs": inputs}

    graph = {
        "1": node("UNETLoader", unet_name=models["high_model"], weight_dtype="default"),
        "2": node("UNETLoader", unet_name=models["low_model"], weight_dtype="default"),
        "3": node("LoraLoaderModelOnly", model=["1", 0], lora_name=models["high_lora"], strength_model=1.0),
        "4": node("LoraLoaderModelOnly", model=["2", 0], lora_name=models["low_lora"], strength_model=1.0),
        "5": node("CLIPLoader", clip_name=models["text_encoder"], type="wan"),
        "6": node("VAELoader", vae_name=models["vae"]),
        "7": node("CLIPTextEncode", clip=["5", 0], text=request["prompt"]),
        "8": node("CLIPTextEncode", clip=["5", 0], text=request["negative_prompt"]),
        "9": node("WanImageToVideo", positive=["7", 0], negative=["8", 0],
                  vae=["6", 0], width=request["width"], height=request["height"],
                  length=request["frames"], batch_size=1),
        "12": node("VAEDecode", samples=["11", 0], vae=["6", 0]),
        "13": node("CreateVideo", images=["12", 0], fps=request["fps"]),
    }
    if uploaded_image is not None:
        graph["14"] = node("LoadImage", image=uploaded_image)
        graph["9"]["inputs"]["start_image"] = ["14", 0]
    for node_id, model_node, latent_node, start, end in (
        ("10", "3", "9", 0, 2), ("11", "4", "10", 2, 4),
    ):
        graph[node_id] = node(
            "KSamplerAdvanced", model=[model_node, 0],
            positive=["9", 0], negative=["9", 1],
            latent_image=[latent_node, 2 if latent_node == "9" else 0],
            add_noise="enable" if start == 0 else "disable",
            noise_seed=request["seed"] if start == 0 else 0,
            steps=4, cfg=1.0, sampler_name="dpmpp_2m_sde", scheduler="sgm_uniform",
            start_at_step=start, end_at_step=end,
            return_with_leftover_noise="enable" if end == 2 else "disable",
        )
    # V3 DynamicCombo API inputs are flattened in submitted prompts; ComfyUI
    # reconstructs the nested dictionaries before calling SaveVideo.execute.
    save = {"video": ["13", 0], "filename_prefix": output_prefix, "format": "mp4"}
    format_spec = input_spec(nodes, "SaveVideo", "format")
    if format_spec and format_spec[0] == "COMFY_DYNAMICCOMBO_V3":
        save["format.codec"] = "h264"
    else:
        save["codec"] = "h264"
    graph["15"] = node("SaveVideo", **save)
    return graph
