"""Install the recommended ComfyUI release and verified LightX2V LoRAs.

Run ``python -m Zoeanimation.install_comfyui --cpu`` on a CPU-only machine.
Base checkpoints, the text encoder and VAE must be installed separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import venv

from .model_profiles import get_profile

REPO = Path(__file__).resolve().parents[1]
PROFILE = "wan22-lightx2v-4step-uncensored"
BLOCK = 8 * 1024 * 1024


def validate_backend_root(path: Path, *, repo: Path = REPO) -> Path:
    """Keep backend files outside tracked source or in ZoeOS's ignored runtime."""
    backend = path.expanduser().resolve()
    repository = repo.resolve()
    managed = repository / ".zoeos_runtime" / "animation" / "backend" / "ComfyUI"
    if backend.is_relative_to(repository) and backend != managed:
        raise ValueError(
            "--backend-root must be outside the ZoeOS checkout or exactly " + str(managed)
        )
    return backend


def write_backend_config(runtime: Path, updates: dict) -> Path:
    """Atomically refresh installation details while preserving app preferences."""
    config_path = runtime / "backend.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    if not isinstance(config, dict):
        raise ValueError("Existing backend.json must contain a JSON object")
    config.update(updates)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=runtime, mode="w", encoding="utf-8", delete=False) as out:
            temporary = Path(out.name)
            json.dump(config, out, indent=2)
            out.write("\n")
        temporary.replace(config_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return config_path


def progress(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def valid_artifact(path: Path, artifact: dict) -> bool:
    if not path.is_file() or path.stat().st_size != artifact["size_bytes"]:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(BLOCK):
            digest.update(chunk)
    return digest.hexdigest() == artifact["sha256"]


def download_artifact(models: Path, artifact: dict) -> Path:
    """Bound the download by its recorded size; publish only after SHA-256 passes."""
    target = models / artifact["relative_path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    if valid_artifact(target, artifact):
        return target
    expected = artifact["size_bytes"]
    if shutil.disk_usage(target.parent).free < expected + 256 * 1024 * 1024:
        raise ValueError(f"Insufficient disk space for {target.name}")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".partial", delete=False) as out:
            temporary = Path(out.name)
            digest, received = hashlib.sha256(), 0
            with urllib.request.urlopen(artifact["download_url"], timeout=60) as source:
                while chunk := source.read(min(BLOCK, expected - received + 1)):
                    received += len(chunk)
                    if received > expected:
                        raise ValueError(f"Download exceeds recorded size: {target.name}")
                    digest.update(chunk)
                    out.write(chunk)
            if received != expected or digest.hexdigest() != artifact["sha256"]:
                raise ValueError(f"Downloaded size or SHA-256 mismatch: {target.name}")
        temporary.replace(target)
        return target
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def checkout(backend: Path, upstream: dict, log) -> str:
    url, ref = upstream["repo_url"], "v" + upstream["recommended_version"]
    remote = subprocess.check_output(
        ["git", "ls-remote", url, f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}"], text=True,
    ).splitlines()
    if not remote:
        raise ValueError(f"Recommended upstream release does not exist: {ref}")
    expected = next((line.split()[0] for line in remote if line.endswith("^{}")), remote[0].split()[0])
    if not backend.exists():
        subprocess.run(["git", "clone", "--depth", "1", "--branch", ref, url, str(backend)],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    origin = subprocess.check_output(["git", "-C", str(backend), "remote", "get-url", "origin"], text=True).strip()
    allowed = {url.lower().removesuffix(".git"), "https://github.com/comfyanonymous/comfyui"}
    if origin.lower().removesuffix(".git") not in allowed:
        raise ValueError("Existing backend origin is not an official ComfyUI repository")
    current = subprocess.check_output(["git", "-C", str(backend), "rev-parse", "HEAD"], text=True).strip()
    modified = subprocess.check_output(
        ["git", "-C", str(backend), "status", "--porcelain", "--untracked-files=no"], text=True,
    ).strip()
    if current != expected or modified:
        raise ValueError(f"Existing ComfyUI must be an unmodified checkout of {ref}; choose a new --backend-root")
    return current


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-root", type=Path, default=REPO.parent / ".zoeos_backends" / "ComfyUI")
    parser.add_argument("--cpu", action="store_true", help="Install CPU-only PyTorch and launch with --cpu")
    args = parser.parse_args(argv)
    runtime = REPO / ".zoeos_runtime" / "animation"
    runtime.mkdir(parents=True, exist_ok=True)
    try:
        backend = validate_backend_root(args.backend_root)
    except ValueError as exc:
        parser.error(str(exc))
    log_path = runtime / "install-comfyui.log"
    try:
        upstream = json.loads((REPO / "Zoeanimation/config/upstreams.json").read_text())["upstreams"]["comfyui"]
        profile = get_profile(PROFILE)
        backend.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as log:
            progress("Checking and installing the recommended ComfyUI release...")
            commit = checkout(backend, upstream, log)
            env = backend / ".venv"
            python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            if not python.exists():
                progress("Creating the isolated ComfyUI Python environment...")
                venv.EnvBuilder(with_pip=True).create(env)
            commands = [[str(python), "-m", "pip", "install", "torch", "torchvision", "torchaudio"]]
            if args.cpu and sys.platform != "darwin":
                commands[0] += ["--index-url", "https://download.pytorch.org/whl/cpu"]
                cpu = subprocess.run([str(python), "-c", "import torch; assert torch.__version__.endswith('+cpu')"],
                                     stdout=log, stderr=subprocess.STDOUT)
                if python.exists() and cpu.returncode != 0:
                    commands[0].append("--force-reinstall")
            commands += [[str(python), "-m", "pip", "install", "-r", str(backend / "requirements.txt")],
                         [str(python), "-m", "pip", "check"]]
            progress("Installing ComfyUI dependencies; full output is saved to " + str(log_path))
            for command in commands:
                subprocess.run(command, cwd=backend, stdout=log, stderr=subprocess.STDOUT, check=True)
        models = backend / "models"
        installed = []
        for item in profile["files"]:
            filename = Path(item["relative_path"]).name
            progress("Downloading or checking LightX2V model: " + filename)
            installed.append(str(download_artifact(models, item)))
            progress("Verified file size and SHA-256: " + filename)
        launch = [str(python), str(backend / "main.py"), "--listen", "127.0.0.1", "--port", "8188", "--disable-auto-launch"]
        if args.cpu:
            launch.append("--cpu")
        config = {"comfyui_url": "http://127.0.0.1:8188", "models_path": str(models),
                  "comfyui_root": str(backend), "cpu": args.cpu, "launch_command": launch}
        write_backend_config(runtime, config)
        progress("ComfyUI installation finished. Backend settings have been saved.")
        print(json.dumps({"status": "installed", "version": upstream["recommended_version"], "commit": commit,
                          "sha256_verified_loras": installed, "backend_config": str(runtime / "backend.json"),
                          "launch_command": shlex.join(launch), "log": str(log_path),
                          "generation_ready": False,
                          "remaining_setup": "Separate Wan2.2 high/low base checkpoints, UMT5 text encoder, Wan VAE and suitable hardware"}, indent=2))
        return 0
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc), "log": str(log_path)}), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
