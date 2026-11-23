"""Local profile/dataset storage. Browser input never selects filesystem paths."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile

MAX_FILE = 64 * 1024 * 1024
MAX_PROFILE = 1024 * 1024 * 1024
MAX_PACKAGE = 256 * 1024 * 1024
ID = re.compile(r"^[a-f0-9]{32}$")
EXTENSIONS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def cleanup_prepared(work: Path) -> None:
    """Prepared audio/features are reproducible, private, and never permanent."""
    prepared = Path(work) / "prepared"
    if prepared.is_symlink():
        prepared.unlink()
    elif prepared.exists():
        shutil.rmtree(prepared)
    for name in ("train.jsonl", "validation.jsonl"):
        (Path(work) / name).unlink(missing_ok=True)


def identifier(value: object) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("invalid_id")
    return value


def probe_audio(path: Path) -> dict:
    executable = shutil.which("ffprobe")
    if not executable:
        raise ValueError("ffprobe_not_installed")
    result = subprocess.run(
        [executable, "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=codec_name,sample_rate,channels,duration:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=20, check=False,
    )
    try:
        data = json.loads(result.stdout)
        stream = data["streams"][0]
        seconds = float(data.get("format", {}).get("duration") or stream.get("duration"))
        rate, channels = int(stream["sample_rate"]), int(stream["channels"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError("audio_decode_failed") from None
    if result.returncode or not math.isfinite(seconds) or not 1 <= seconds <= 1800:
        raise ValueError("audio_must_be_1_to_1800_seconds")
    if rate < 8000 or channels < 1 or channels > 8:
        raise ValueError("unsupported_audio_stream")
    return {"seconds": round(seconds, 3), "sample_rate": rate, "channels": channels,
            "codec": stream.get("codec_name"), "speaker_identity_verified": False}


class Store:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = threading.RLock()
        self.uploads: dict[str, dict] = {}
        self.importer = self.import_profile
        self.expire_uploads()

    def profile_dir(self, profile_id: str) -> Path:
        return self.root / "profiles" / identifier(profile_id)

    def load(self, profile_id: str) -> dict:
        try:
            return json.loads((self.profile_dir(profile_id) / "profile.json").read_text())
        except FileNotFoundError:
            raise ValueError("profile_not_found") from None

    def save(self, profile: dict) -> None:
        atomic_json(self.profile_dir(profile["id"]) / "profile.json", profile)

    def create(self, name: str, authorised: bool) -> dict:
        if not isinstance(name, str):
            raise ValueError("profile_name_must_be_text")
        name = name.strip()
        if not name or len(name) > 80 or any(ord(c) < 32 for c in name):
            raise ValueError("profile_name_must_be_1_to_80_characters")
        if authorised is not True:
            raise ValueError("voice_authorisation_required")
        with self.lock:
            profile = {"id": uuid.uuid4().hex, "name": name, "schema_version": 1,
                       "created_at": time.time(), "authorisation": {"attested": True,
                       "record_id": uuid.uuid4().hex, "recorded_at": time.time()},
                       "samples": [], "checkpoints": [], "selected_checkpoint": None,
                       "state": "untrained", "engine": "ZoeVoiceGen", "engine_version": "1.3"}
            self.save(profile)
            return profile

    def list_profiles(self) -> list[dict]:
        with self.lock:
            return [self.load(p.parent.name) for p in sorted((self.root / "profiles").glob("*/profile.json"))]

    def active_id(self) -> str | None:
        path = self.root / "selection.json"
        if not path.exists():
            return None
        try:
            selection = json.loads(path.read_text())
            if not isinstance(selection, dict) or "profile_id" not in selection:
                raise ValueError("invalid_voice_selection")
            value = selection["profile_id"]
            return None if value is None else identifier(value)
        except (ValueError, OSError, TypeError) as exc:
            raise ValueError("invalid_voice_selection") from exc

    def select(self, profile_id: str) -> dict:
        with self.lock:
            profile = self.load(profile_id)
            atomic_json(self.root / "selection.json", {"profile_id": profile_id})
            return profile

    def expire_uploads(self) -> None:
        with self.lock:
            for path in (self.root / "uploads").glob("*"):
                if path.is_file() and time.time() - path.stat().st_mtime > 3600:
                    path.unlink(missing_ok=True)
                    self.uploads.pop(path.stem, None)

    def begin(self, profile_id: str, filename: str, size: int, *, package: bool = False) -> dict:
        if type(size) is not int or not 0 < size <= (MAX_PACKAGE if package else MAX_FILE):
            raise ValueError("upload_size_limit")
        suffix = Path(str(filename)).suffix.lower()
        if suffix not in ({".zvoice"} if package else EXTENSIONS):
            raise ValueError("unsupported_file_type")
        with self.lock:
            self.expire_uploads()
            if len(self.uploads) >= 4:
                raise ValueError("too_many_active_uploads")
            if not package:
                profile = self.load(profile_id)
                reserved = sum(u["size"] for u in self.uploads.values() if u["profile_id"] == profile_id)
                if len(profile["samples"]) >= 200 or sum(s["bytes"] for s in profile["samples"]) + reserved + size > MAX_PROFILE:
                    raise ValueError("profile_dataset_limit")
            upload_id = uuid.uuid4().hex
            path = self.root / "uploads" / (upload_id + suffix)
            path.parent.mkdir(exist_ok=True)
            path.touch(mode=0o600)
            self.uploads[upload_id] = {"profile_id": profile_id, "filename": Path(filename.replace("\\", "/")).name[:180],
                                      "size": size, "received": 0, "index": 0, "path": path, "package": package}
            return {"upload_id": upload_id, "chunk_bytes": 384 * 1024}

    def chunk(self, upload_id: str, index: int, encoded: str) -> dict:
        with self.lock:
            upload = self.uploads.get(identifier(upload_id))
            if upload is None:
                raise ValueError("upload_not_found")
            if type(index) is not int or index != upload["index"]:
                raise ValueError("chunk_out_of_order")
            if not isinstance(encoded, str) or len(encoded) > 524288:
                raise ValueError("chunk_too_large")
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (ValueError, TypeError):
                raise ValueError("invalid_chunk") from None
            if not raw or upload["received"] + len(raw) > upload["size"]:
                raise ValueError("upload_size_exceeded")
            with upload["path"].open("ab") as stream:
                stream.write(raw)
            upload["received"] += len(raw)
            upload["index"] += 1
            return {"received": upload["received"], "total": upload["size"]}

    def cancel_upload(self, upload_id: str) -> None:
        with self.lock:
            upload = self.uploads.pop(identifier(upload_id), None)
            if upload:
                upload["path"].unlink(missing_ok=True)

    def commit(self, upload_id: str, expected_sha256: str | None = None) -> dict:
        with self.lock:
            upload = self.uploads.get(identifier(upload_id))
            if not upload or upload["received"] != upload["size"]:
                raise ValueError("upload_incomplete")
            source = upload["path"]
            sha = digest(source)
            if expected_sha256 and expected_sha256 != sha:
                raise ValueError("upload_checksum_mismatch")
            if upload["package"]:
                # Foreign pickled checkpoints are never deserialised by an upload.
                result = self.importer(source)
            else:
                metadata = probe_audio(source)
                profile = self.load(upload["profile_id"])
                prior = next((s for s in profile["samples"] if s["sha256"] == sha), None)
                if prior:
                    result = {"sample": prior, "duplicate": True}
                else:
                    sample = {"id": uuid.uuid4().hex, "filename": upload["filename"], "sha256": sha,
                              "bytes": upload["size"], "suffix": source.suffix, **metadata}
                    dest = self.profile_dir(profile["id"]) / "recordings" / (sample["id"] + sample["suffix"])
                    dest.parent.mkdir(exist_ok=True)
                    shutil.copyfile(source, dest)
                    profile["samples"].append(sample)
                    self.save(profile)
                    result = {"sample": sample, "duplicate": False}
            self.cancel_upload(upload_id)
            return result

    def sample_path(self, profile_id: str, sample_id: str) -> Path:
        profile = self.load(profile_id)
        sample = next((s for s in profile["samples"] if s["id"] == identifier(sample_id)), None)
        if not sample:
            raise ValueError("sample_not_found")
        path = self.profile_dir(profile_id) / "recordings" / (sample["id"] + sample["suffix"])
        if path.is_symlink() or not path.is_file() or digest(path) != sample["sha256"]:
            raise ValueError("sample_integrity_failed")
        return path

    def remove_sample(self, profile_id: str, sample_id: str) -> None:
        with self.lock:
            path = self.sample_path(profile_id, sample_id)
            profile = self.load(profile_id)
            from .lifecycle import wait_for_worker_release
            related = []
            for metadata_path in (self.root / "jobs").glob("*/job.json"):
                job = json.loads(metadata_path.read_text())
                if job.get("profile_id") == profile_id:
                    wait_for_worker_release(metadata_path.parent, timeout=0)
                    related.append(metadata_path.parent)
            for work in related:
                cleanup_prepared(work)
            profile["samples"] = [s for s in profile["samples"] if s["id"] != sample_id]
            self.save(profile)
            path.unlink()

    def export_profile(self, profile_id: str) -> bytes:
        """Portable identity/dataset manifest, without private recordings or pickles."""
        profile = self.load(profile_id)
        public = {"format": "zoevoicegen.studio.profile.v1", "name": profile["name"],
                  "version": "1.0", "metadata": {"engine_version": "1.3", "source_profile_id": profile_id},
                  "samples": [{k: s[k] for k in ("sha256", "seconds", "sample_rate")} for s in profile["samples"]],
                  "checkpoints": [{k: c[k] for k in ("sha256", "epoch", "quality_tier")} for c in profile["checkpoints"]],
                  "contains_recordings": False, "contains_model_weights": False}
        data = json.dumps(public, allow_nan=False).encode()
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("profile.json", data)
            archive.writestr("SHA256SUMS.json", json.dumps({"profile.json": hashlib.sha256(data).hexdigest()}))
        return output.getvalue()

    def import_profile(self, source: Path) -> dict:
        """Import metadata only. Unsafe legacy weight files are refused, not loaded."""
        with zipfile.ZipFile(source) as archive:
            infos = archive.infolist()
            if len(infos) != 2 or {i.filename for i in infos} != {"profile.json", "SHA256SUMS.json"}:
                raise ValueError("profile_import_metadata_only_no_model_weights")
            if any(i.file_size > 1024 * 1024 or stat.S_ISLNK(i.external_attr >> 16) for i in infos):
                raise ValueError("unsafe_profile_package")
            raw = archive.read("profile.json")
            sums = json.loads(archive.read("SHA256SUMS.json"))
            if not isinstance(sums, dict) or sums.get("profile.json") != hashlib.sha256(raw).hexdigest():
                raise ValueError("profile_checksum_mismatch")
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get("format") != "zoevoicegen.studio.profile.v1":
                raise ValueError("unsupported_profile_format")
        profile = self.create(data.get("name", ""), True)
        profile["imported_metadata"] = {"source_sha256": digest(source), "contains_model_weights": False}
        self.save(profile)
        return {"profile": profile, "notice": "Metadata imported. Add your authorised recordings and train locally; no model weights were imported."}


def resolve_engine(module_root: Path, runtime_root: Path) -> Path:
    """Verify immutable v1.3 bytes and every cached source file before use."""
    current = json.loads((module_root / "CURRENT.json").read_text())
    release = (module_root / current["release_path"]).resolve()
    if module_root.resolve() not in release.parents:
        raise ValueError("release_path_outside_module")
    encoded = "".join(p.read_text("ascii").strip() for p in sorted(release.glob(current["archive_parts_glob"])))
    raw = base64.b64decode(encoded, validate=True)
    checksum = hashlib.sha256(raw).hexdigest()
    if checksum != current["archive_sha256"]:
        raise ValueError("voicegen_module_checksum_mismatch")
    target = runtime_root / "engine" / checksum
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        if len(infos) > 1000 or sum(i.file_size for i in infos) > 32 * 1024 * 1024:
            raise ValueError("engine_archive_limit")
        for item in infos:
            rel = PurePosixPath(item.filename)
            if rel.is_absolute() or ".." in rel.parts or "\\" in item.filename or stat.S_ISLNK(item.external_attr >> 16):
                raise ValueError("unsafe_engine_archive")
            path = target.joinpath(*rel.parts)
            if item.is_dir():
                continue
            expected = archive.read(item)
            if target.resolve() not in path.resolve().parents or path.is_symlink():
                raise ValueError("unsafe_engine_cache")
            if not path.is_file() or path.read_bytes() != expected:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(expected)
    backend = (target / current["entrypoint"]).resolve()
    if target.resolve() not in backend.parents or not backend.is_file():
        raise ValueError("engine_entrypoint_missing")
    return backend.parent
