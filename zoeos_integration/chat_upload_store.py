"""Bounded, session-scoped storage for general ChatBox attachments."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import stat
import threading
import uuid

from .attachment_context import classify


_ATTACHMENT_ID = re.compile(r"chat_[0-9a-f]{32}\Z")
_CHUNK_BYTES = 1024 * 1024
_SNIFF_BYTES = 4096
_MAX_METADATA_BYTES = 16384
_MP4_BRANDS = {
    b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"mp41",
    b"mp42", b"avc1", b"dash", b"M4V ", b"M4VH", b"M4VP", b"MSNV",
    b"3gp4", b"3gp5", b"3g2a",
}
_IMAGE_BRANDS = {b"avif", b"avis", b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}


def _safe_filename(value: object) -> str:
    # Backslashes are separators even when the server runs on POSIX.
    name = str(value or "attachment.bin").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r'[\x00-\x1f\x7f<>:"|?*]', "_", name).strip(" .")[:180]
    if not name:
        return "attachment.bin"
    if re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", name.split(".", 1)[0], re.I):
        name = "_" + name
    return name


def _media_type(prefix: bytes, size: int, filename: str) -> tuple[str, str]:
    """Only byte signatures can grant an inline image or video media type."""
    if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "image/png"
    if prefix.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg"
    if prefix.startswith((b"GIF87a", b"GIF89a")):
        return "image", "image/gif"
    if prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
        return "image", "image/webp"
    if len(prefix) >= 16 and prefix[4:8] == b"ftyp":
        box_size = int.from_bytes(prefix[:4], "big")
        if 16 <= box_size <= size:
            brands = {prefix[8:12]}
            brands.update(prefix[i:i + 4] for i in range(16, min(box_size, len(prefix)) - 3, 4))
            if brands & _IMAGE_BRANDS:
                return "file", "application/octet-stream"
            if b"qt  " in brands:
                return "video", "video/quicktime"
            if brands & _MP4_BRANDS:
                return "video", "video/mp4"
    if prefix.startswith(b"\x1a\x45\xdf\xa3"):
        # EBML's DocType element identifies WebM, rather than merely Matroska.
        index = prefix.find(b"\x42\x82", 4)
        if index >= 0 and index + 2 < len(prefix):
            first = prefix[index + 2]
            width = next((n for n in range(1, 9) if first & (1 << (8 - n))), 0)
            if width and index + 2 + width <= len(prefix):
                raw = prefix[index + 2:index + 2 + width]
                length = int.from_bytes(raw, "big") & ((1 << (7 * width)) - 1)
                start = index + 2 + width
                if length == 4 and prefix[start:start + length] == b"webm":
                    return "video", "video/webm"

    # A misleading extension or client MIME must never enable inline content.
    category, _ = classify(filename, "application/octet-stream")
    guessed = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    if category not in {"document", "archive"}:
        return "file", "application/octet-stream"
    if guessed.startswith(("image/", "video/")) or guessed in {"text/html", "image/svg+xml"}:
        guessed = "application/octet-stream"
    return category, guessed


class ChatUploadStore:
    """Store uploads owned by one running ChatBox server session.

    Disk metadata is a mirror of authoritative in-memory records, not an input
    from the browser. Restarting creates a new session; previous session files
    cannot be addressed. Public records never expose filesystem paths.
    """

    max_attachments = 8
    max_turn_bytes = 128 * 1024 * 1024

    def __init__(self, root: str | os.PathLike, max_bytes: int = 64 * 1024 * 1024):
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes <= 0:
            raise ValueError("invalid_attachment_limit")
        requested = Path(root).absolute()
        if requested.is_symlink():
            raise ValueError("invalid_attachment_root")
        requested.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root = requested.resolve()
        os.chmod(self.root, 0o700)
        info = self.root.stat()
        self._root_identity = (info.st_dev, info.st_ino)
        self.max_bytes = max_bytes
        self._lock = threading.RLock()
        self._records: dict[str, dict] = {}
        self._file_identities: dict[str, tuple[int, int]] = {}

    @staticmethod
    def _id(value: object) -> str:
        if not isinstance(value, str) or not _ATTACHMENT_ID.fullmatch(value):
            raise ValueError("invalid_attachment_id")
        return value

    @contextmanager
    def _directory(self):
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(self.root, flags)
        except OSError as exc:
            raise ValueError("invalid_attachment_root") from exc
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != self._root_identity:
                raise ValueError("invalid_attachment_root")
            yield descriptor
        finally:
            os.close(descriptor)

    @staticmethod
    def _open(directory: int, name: str, flags: int, mode: int = 0o600):
        descriptor = os.open(name, flags | getattr(os, "O_NOFOLLOW", 0), mode, dir_fd=directory)
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            os.close(descriptor)
            raise ValueError("attachment_integrity_mismatch")
        return descriptor

    def upload(self, stream, length: int, filename: str, content_type: str | None = None) -> dict:
        """Read exactly Content-Length bytes, without consuming the next request."""
        if isinstance(length, bool) or not isinstance(length, int) or length < 0:
            raise ValueError("invalid_attachment_size")
        if length > self.max_bytes:
            raise ValueError("attachment_too_large")
        name = _safe_filename(filename)
        attachment_id = "chat_" + uuid.uuid4().hex
        blob_name = attachment_id + ".bin"
        metadata_name = attachment_id + ".json"
        upload_name = attachment_id + ".upload"
        temporary_metadata = attachment_id + ".meta.tmp"
        with self._lock, self._directory() as directory:
            owned: set[str] = set()
            try:
                descriptor = self._open(directory, upload_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                owned.add(upload_name)
                digest = hashlib.sha256()
                prefix = bytearray()
                received = 0
                with os.fdopen(descriptor, "wb") as output:
                    while received < length:
                        requested = min(_CHUNK_BYTES, length - received)
                        chunk = stream.read(requested)
                        if not isinstance(chunk, bytes) or not chunk:
                            raise ValueError("attachment_incomplete")
                        if len(chunk) > requested:
                            raise ValueError("attachment_size_exceeded")
                        output.write(chunk)
                        digest.update(chunk)
                        prefix.extend(chunk[:max(0, _SNIFF_BYTES - len(prefix))])
                        received += len(chunk)
                    output.flush()
                    os.fsync(output.fileno())
                    info = os.fstat(output.fileno())
                    if info.st_size != length:
                        raise ValueError("attachment_incomplete")
                    identity = (info.st_dev, info.st_ino)
                category, media_type = _media_type(bytes(prefix), length, name)
                record = {
                    "attachment_id": attachment_id,
                    "name": name,
                    "filename": name,
                    "kind": category,
                    "category": category,
                    "content_type": media_type,
                    "media_type": media_type,
                    "size_bytes": received,
                    "sha256": digest.hexdigest(),
                    "url": "/api/chat/attachments?attachment_id=" + attachment_id,
                }
                descriptor = self._open(directory, temporary_metadata, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                owned.add(temporary_metadata)
                with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                    json.dump(record, output, ensure_ascii=False)
                    output.flush()
                    os.fsync(output.fileno())
                # Link publication is atomic and cannot overwrite another file.
                os.link(upload_name, blob_name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
                owned.add(blob_name)
                os.unlink(upload_name, dir_fd=directory)
                owned.remove(upload_name)
                os.link(temporary_metadata, metadata_name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
                owned.add(metadata_name)
                os.unlink(temporary_metadata, dir_fd=directory)
                owned.remove(temporary_metadata)
                self._records[attachment_id] = record
                self._file_identities[attachment_id] = identity
                return dict(record)
            except BaseException:
                for item in owned:
                    try:
                        os.unlink(item, dir_fd=directory)
                    except FileNotFoundError:
                        pass
                raise

    def get(self, attachment_id: str) -> dict:
        """Return trusted metadata after verifying the stored bytes and mirror."""
        attachment_id = self._id(attachment_id)
        with self._lock:
            record = self._records.get(attachment_id)
            if record is None:
                raise ValueError("attachment_not_found")
            try:
                with self._directory() as directory:
                    descriptor = self._open(directory, attachment_id + ".json", os.O_RDONLY)
                    with os.fdopen(descriptor, "rb") as source:
                        if os.fstat(source.fileno()).st_size > _MAX_METADATA_BYTES:
                            raise ValueError("attachment_integrity_mismatch")
                        mirrored = json.loads(source.read(_MAX_METADATA_BYTES + 1))
                    if mirrored != record:
                        raise ValueError("attachment_integrity_mismatch")
                    descriptor = self._open(directory, attachment_id + ".bin", os.O_RDONLY)
                    with os.fdopen(descriptor, "rb") as source:
                        before = os.fstat(source.fileno())
                        if (before.st_dev, before.st_ino) != self._file_identities[attachment_id]:
                            raise ValueError("attachment_integrity_mismatch")
                        if before.st_size != record["size_bytes"]:
                            raise ValueError("attachment_integrity_mismatch")
                        digest = hashlib.sha256()
                        remaining = record["size_bytes"]
                        while remaining:
                            chunk = source.read(min(_CHUNK_BYTES, remaining))
                            if not chunk:
                                raise ValueError("attachment_integrity_mismatch")
                            digest.update(chunk)
                            remaining -= len(chunk)
                        if source.read(1):
                            raise ValueError("attachment_integrity_mismatch")
                        after = os.fstat(source.fileno())
                    if digest.hexdigest() != record["sha256"] or (
                        before.st_size, before.st_mtime_ns, before.st_ctime_ns
                    ) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                        raise ValueError("attachment_integrity_mismatch")
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise ValueError("attachment_integrity_mismatch") from exc
            return {**record, "path": str(self.root / (attachment_id + ".bin"))}

    def resolve(self, attachment_ids: list[str]) -> list[dict]:
        if not isinstance(attachment_ids, list):
            raise ValueError("invalid_attachment_ids")
        if len(attachment_ids) > self.max_attachments:
            raise ValueError("too_many_attachments")
        with self._lock:
            ids = [self._id(value) for value in attachment_ids]
            if any(value not in self._records for value in ids):
                raise ValueError("attachment_not_found")
            if sum(self._records[value]["size_bytes"] for value in ids) > self.max_turn_bytes:
                raise ValueError("attachments_too_large")
            return [self.get(value) for value in ids]

    def remove(self, attachment_id: str) -> bool:
        attachment_id = self._id(attachment_id)
        with self._lock:
            if attachment_id not in self._records:
                return False
            with self._directory() as directory:
                for suffix in (".json", ".bin"):
                    try:
                        os.unlink(attachment_id + suffix, dir_fd=directory)
                    except FileNotFoundError:
                        pass
            del self._records[attachment_id]
            del self._file_identities[attachment_id]
            return True
