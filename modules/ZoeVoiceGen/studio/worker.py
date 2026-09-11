"""Allowlisted local VC worker using the checksum-pinned ZoeVoiceGen engine.

This deliberately labels the MFCC/pYIN/Griffin-Lim path as engineering quality.
It neither downloads models nor interprets uploaded Python/pickle packages.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
import traceback


def emit(phase: str, **values) -> None:
    print("ZVG_EVENT " + json.dumps({"phase": phase, **values}, allow_nan=False), flush=True)


def fingerprint(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def doctor() -> dict:
    blockers = []
    if os.name != "posix":
        blockers.append("training_parent_guard_requires_posix")
    for name in ("torch", "numpy", "librosa", "soundfile", "zoevoicegen.training.vc_trainer"):
        try:
            importlib.import_module(name)
        except Exception:
            blockers.append("missing_or_broken:" + name)
    for executable in ("ffmpeg", "ffprobe"):
        if not shutil.which(executable):
            blockers.append("missing:" + executable)
    return {"ready": not blockers, "blockers": blockers,
            "quality_tier": "engineering", "tts_training_ready": False,
            "hq_training_ready": False,
            "hq_blocker": "Production backend compatibility and quality have not been validated for this trainer."}


def prepare(spec: dict, work: Path) -> tuple[Path, Path]:
    import numpy as np
    from zoevoicegen.audio.io import load_audio, save_audio
    from zoevoicegen.audio.quality import analyze_quality
    from zoevoicegen.isolation import IsolationConfig, VoiceIsolationPipeline
    from zoevoicegen.training.features import extract_feature_file

    prepared = work / "prepared"
    prepared.mkdir(exist_ok=True)
    manifests = {"train": [], "validation": []}
    samples = spec["samples"]
    # Split by original recording, not adjacent segments from one recording.
    validation_ids = {samples[-1]["id"]}
    for index, sample in enumerate(samples):
        source = Path(sample["path"])
        if fingerprint(source) != sample["sha256"]:
            raise ValueError("dataset_integrity_changed")
        emit("preparing", recording=index + 1, recordings=len(samples))
        clean = prepared / (sample["id"] + ".clean.wav")
        # Cleanup is not represented as music or overlapping-speaker removal.
        VoiceIsolationPipeline(IsolationConfig(mode="cleanup", cleanup=True, sample_rate=44100)).isolate(source, clean)
        y, sr = load_audio(clean, 44100, True)
        split = "validation" if sample["id"] in validation_ids else "train"
        for offset in range(0, len(y), sr * 8):
            segment = y[offset:offset + sr * 8]
            if len(segment) < sr:
                continue
            quality = analyze_quality(segment, sr)
            if quality.rms < .001 or quality.clipping_fraction > .02 or quality.score < 35:
                continue
            wav = prepared / f"{sample['id']}_{offset}.wav"
            save_audio(wav, segment, sr)
            emit("extracting", recording=index + 1, recordings=len(samples))
            features = wav.with_suffix(".features.npz")
            extract_feature_file(wav, features, "mfcc", None, "pyin", None, "cpu", "bigvgan44k")
            with np.load(features, allow_pickle=False) as data:
                if not all(np.isfinite(data[k]).all() for k in ("content", "f0", "mel")):
                    raise ValueError("nonfinite_training_features")
            manifests[split].append({"path": str(wav.relative_to(work)), "speaker": spec["profile_id"],
                                     "recording_id": sample["id"], "quality": quality.to_dict()})
    if not manifests["train"] or not manifests["validation"]:
        raise ValueError("need_two_usable_recordings_for_train_validation_split")
    for split, rows in manifests.items():
        (work / f"{split}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return work / "train.jsonl", work / "validation.jsonl"


def train(spec: dict, work: Path) -> dict:
    import numpy as np
    import torch
    from zoevoicegen.models.vc import ConditionalMelVC
    from zoevoicegen.training.vc_trainer import train_vc, FeatureDataset
    from zoevoicegen.inference.vc import VCConverter

    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
    torch.manual_seed(7)
    manifest, validation = prepare(spec, work)
    latest = work / "checkpoint.pt"
    start = 0
    resume = spec.get("resume_checkpoint")
    if resume:
        if fingerprint(Path(resume)) != spec["resume_sha256"]:
            raise ValueError("resume_checkpoint_integrity_failed")
        ck = torch.load(resume, map_location="cpu", weights_only=True)
        start = int(ck["epoch"]) + 1
        if start >= spec["epochs"]:
            raise ValueError("resume_total_epochs_must_exceed_checkpoint_epoch")
    history = []
    for epoch in range(start, spec["epochs"]):
        emit("training", epoch=epoch, total_epochs=spec["epochs"])
        candidate = work / "checkpoint.next.pt"
        train_vc(manifest, work, candidate, epochs=epoch + 1, batch_size=spec["batch_size"],
                 device="cpu", resume=resume, max_frames=256)
        ck = torch.load(candidate, map_location="cpu", weights_only=True)
        if not ck.get("model") or not all(torch.isfinite(t).all() for t in ck["model"].values()):
            raise ValueError("invalid_checkpoint_tensors")
        candidate.replace(latest)
        resume = str(latest)
        entry = ck["history"][-1]
        history.append(entry)
        emit("training", epoch=epoch + 1, total_epochs=spec["epochs"], loss=entry["mel_l1"],
             checkpoint_sha256=fingerprint(latest))
    emit("validating", epoch=spec["epochs"], total_epochs=spec["epochs"])
    ck = torch.load(latest, map_location="cpu", weights_only=True)
    cfg = ck["config"]
    model = ConditionalMelVC(content_dim=cfg["content_dim"], n_mels=cfg["n_mels"], n_speakers=cfg["n_speakers"])
    model.load_state_dict(ck["model"], strict=True)
    model.eval()
    heldout = FeatureDataset(validation, work, speaker_to_id=cfg["speaker_to_id"], max_frames=256)
    losses = []
    with torch.inference_mode():
        for i in range(len(heldout)):
            c, f, mel, speaker = heldout[i]
            pred = model(c.unsqueeze(0), f.unsqueeze(0), speaker.unsqueeze(0))[0]
            losses.append(float(torch.nn.functional.l1_loss(pred, mel)))
    if not losses or not all(np.isfinite(losses)):
        raise ValueError("invalid_validation_metrics")
    first = json.loads(validation.read_text().splitlines()[0])
    preview = work / "preview.wav"
    VCConverter(latest, device="cpu", content_backend="mfcc", pitch_backend="pyin", vocoder_backend="fallback").convert(work / first["path"], preview)
    from zoevoicegen.audio.io import load_audio
    audio, rate = load_audio(preview, None, True)
    if not len(audio) or not np.isfinite(audio).all() or np.max(np.abs(audio)) < 1e-7:
        raise ValueError("invalid_validation_audio")
    result = {"checkpoint_sha256": fingerprint(latest), "preview_sha256": fingerprint(preview),
              "epoch": int(ck["epoch"]) + 1, "quality_tier": "engineering", "human_reviewed": False,
              "validation_mel_l1": float(np.mean(losses)), "history": history,
              "validation_split": "held_out_original_recording", "sample_rate": int(rate),
              "backend_config": {"content_backend": "mfcc", "pitch_backend": "pyin", "vocoder_backend": "fallback"}}
    (work / "result.json").write_text(json.dumps(result, allow_nan=False, indent=2))
    emit("completed", **result)
    return result


def convert(spec: dict, work: Path) -> dict:
    import numpy as np
    import torch
    from zoevoicegen.inference.vc import VCConverter
    from zoevoicegen.audio.io import load_audio
    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
    checkpoint = Path(spec["checkpoint"])
    if fingerprint(checkpoint) != spec["checkpoint_sha256"]:
        raise ValueError("checkpoint_integrity_failed")
    from zoevoicegen.isolation import IsolationConfig, VoiceIsolationPipeline
    clean = work / "source.isolated.wav"
    # Engineering conversion always cleans the isolated input, without
    # auto-loading optional separation weights or triggering a network fetch.
    # Mixed audio must go through the separately configured ZoeIsolate first.
    isolation = VoiceIsolationPipeline(IsolationConfig(mode="cleanup", cleanup=True,
                                                      sample_rate=44100, keep_intermediates=False))
    isolation.isolate(spec["source"], clean)
    output = work / "converted.wav"
    VCConverter(checkpoint, device="cpu", **spec["backend_config"]).convert(clean, output)
    audio, rate = load_audio(output, None, True)
    if not len(audio) or not np.isfinite(audio).all() or np.max(np.abs(audio)) < 1e-7:
        raise ValueError("invalid_conversion_audio")
    return {"sample_rate": int(rate), "duration_seconds": len(audio) / rate, "channels": 1}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", required=True)
    parser.add_argument("--doctor", action="store_true")
    parser.add_argument("--spec")
    parser.add_argument("--work")
    parser.add_argument("--convert", action="store_true")
    parser.add_argument("--import-package")
    parser.add_argument("--export-package")
    parser.add_argument("--package-name", default="Voice")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(args.engine).resolve()))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
    if args.doctor:
        print(json.dumps(doctor()))
        return 0
    try:
        if args.import_package or args.export_package:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from portable import restore, pack
            work = Path(args.work)
            if args.import_package:
                result = restore(Path(args.import_package), work / "checkpoint.pt")
                (work / "import.json").write_text(json.dumps(result))
            else:
                (work / "export.zvoice").write_bytes(pack(args.package_name, Path(args.export_package)))
            return 0
        spec = json.loads(Path(args.spec).read_text())
        result = convert(spec, Path(args.work)) if args.convert else train(spec, Path(args.work))
        if args.convert:
            print("ZVG_RESULT " + json.dumps(result), flush=True)
        return 0
    except Exception as exc:
        # Store the diagnostic in the local job folder, not chat/provenance.
        (Path(args.work) / "error.log").write_text(traceback.format_exc())
        emit("failed", error=type(exc).__name__, detail=str(exc)[:240])
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
