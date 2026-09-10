"""Portable .zvoice packages contain data-only tensors, never pickled code."""
from __future__ import annotations
import hashlib
import io
import json
from pathlib import Path
import stat
import zipfile

FORMAT = "zoevoicegen.studio.voice.v1"
MAX_TOTAL = 128 * 1024 * 1024
NAMES = {"profile.json", "checkpoint.json", "model.safetensors", "SHA256SUMS.json"}


def pack(name: str, checkpoint: Path) -> bytes:
    import torch
    from safetensors.torch import save
    ck = torch.load(checkpoint, map_location="cpu", weights_only=True)
    files = {
        "profile.json": json.dumps({"format": FORMAT, "name": name, "contains_model_weights": True,
                                    "contains_recordings": False, "quality_tier": "engineering"}).encode(),
        "checkpoint.json": json.dumps({"config": ck["config"], "epoch": ck["epoch"]}, allow_nan=False).encode(),
        "model.safetensors": save({k: v.detach().cpu().contiguous() for k, v in ck["model"].items()}),
    }
    files["SHA256SUMS.json"] = json.dumps({k: hashlib.sha256(v).hexdigest() for k, v in files.items()}).encode()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return output.getvalue()


def inspect(source: Path) -> tuple[dict, dict, bytes]:
    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        if len(infos) != 4 or {i.filename for i in infos} != NAMES:
            raise ValueError("unsupported_or_unsafe_voice_package")
        if sum(i.file_size for i in infos) > MAX_TOTAL or any(stat.S_ISLNK(i.external_attr >> 16) for i in infos):
            raise ValueError("voice_package_size_or_link_limit")
        if any(i.file_size > 65536 for i in infos if i.filename != "model.safetensors"):
            raise ValueError("voice_package_metadata_limit")
        files = {i.filename: archive.read(i) for i in infos}
    sums = json.loads(files.pop("SHA256SUMS.json"))
    if not isinstance(sums, dict) or set(sums) != set(files) or any(sums[k] != hashlib.sha256(v).hexdigest() for k, v in files.items()):
        raise ValueError("voice_package_checksum_mismatch")
    profile, checkpoint = json.loads(files["profile.json"]), json.loads(files["checkpoint.json"])
    if not isinstance(profile, dict) or not isinstance(checkpoint, dict):
        raise ValueError("voice_package_metadata_must_be_objects")
    if profile.get("format") != FORMAT:
        raise ValueError("voice_package_format_not_supported")
    cfg = checkpoint.get("config", {})
    if not isinstance(cfg, dict):
        raise ValueError("voice_package_config_must_be_object")
    if cfg.get("content_dim") != 40 or cfg.get("n_mels") != 128 or cfg.get("n_speakers") != 1:
        raise ValueError("voice_package_architecture_not_supported")
    if cfg.get("sample_rate") != 44100 or cfg.get("hop_length") != 512 or cfg.get("mel_compression") != "log_magnitude":
        raise ValueError("voice_package_spectral_format_mismatch")
    if type(checkpoint.get("epoch")) is not int or not 0 <= checkpoint["epoch"] < 200:
        raise ValueError("invalid_checkpoint_epoch")
    mapping = cfg.get("speaker_to_id", {})
    if not isinstance(mapping, dict) or len(mapping) != 1 or list(mapping.values()) != [0]:
        raise ValueError("unsupported_speaker_mapping")
    return profile, checkpoint, files["model.safetensors"]


def restore(source: Path, output: Path) -> dict:
    import torch
    from safetensors.torch import load
    from zoevoicegen.models.vc import ConditionalMelVC
    profile, ck, raw = inspect(source)
    weights = load(raw)
    expected = ConditionalMelVC(content_dim=40, n_mels=128, n_speakers=1)
    for name, tensor in weights.items():
        if tensor.layout != torch.strided or tensor.dtype != torch.float32 or not torch.isfinite(tensor).all():
            raise ValueError("invalid_portable_tensor")
    expected.load_state_dict(weights, strict=True)
    torch.save({"model": weights, "config": ck["config"], "epoch": ck["epoch"], "history": []}, output)
    return {"name": profile["name"], "epoch": ck["epoch"] + 1}
