from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable
import hashlib
import os
import re
import stat
import unicodedata

from .errors import CodingRepositoryError
from .policy import CodingRuntimePolicy


_SENSITIVE_FILENAMES = {
    ".env", ".netrc", ".npmrc", ".pypirc", "auth.json", "credentials",
    "credentials.json", "id_dsa", "id_ecdsa", "id_ed25519", "id_rsa",
    "secrets.json", "token", "token.json", "tokens.json",
}
_SENSITIVE_SUFFIXES = (".key", ".keystore", ".p12", ".pem", ".pfx")
_PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
_KNOWN_SECRET_RE = re.compile(
    r"(?:AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9_]{24,}|sk-[A-Za-z0-9_-]{20,})"
)
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|password|private[_-]?key|secret)\b\s*[\"']?\s*[:=]\s*([\"'])([^\r\n]+?)\2"
)
_SAFE_VALUE_MARKERS = (
    "example", "fake", "getenv", "os.environ", "placeholder", "process.env", "redacted",
    "replace_me", "replace-me", "test", "your_", "your-", "${", "<", "none", "null",
)
_BIDI_CONTROLS = frozenset(chr(value) for value in range(0x202A, 0x202F)) | frozenset(
    chr(value) for value in range(0x2066, 0x206A)
)


def normalize_relative_path(raw: str, policy: CodingRuntimePolicy) -> str:
    if not isinstance(raw, str):
        raise CodingRepositoryError("path_must_be_string")
    if not raw or not raw.strip() or raw != raw.strip():
        raise CodingRepositoryError("empty_path")
    if "\x00" in raw:
        raise CodingRepositoryError("path_contains_nul")
    if "\\" in raw:
        raise CodingRepositoryError("backslash_path_forbidden")
    if unicodedata.normalize("NFC", raw) != raw:
        raise CodingRepositoryError("non_normalized_path_forbidden")
    if any(ord(char) < 32 or ord(char) == 127 or char in _BIDI_CONTROLS for char in raw):
        raise CodingRepositoryError("path_control_character_forbidden")
    if len(raw) > policy.max_path_chars:
        raise CodingRepositoryError("path_too_long")
    if raw.startswith(("/", "//", "~")) or re.match(r"^[A-Za-z]:", raw):
        raise CodingRepositoryError("absolute_path_forbidden")
    raw_parts = raw.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise CodingRepositoryError("path_traversal_forbidden")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise CodingRepositoryError("path_traversal_forbidden")
    if any(len(part) > policy.max_path_component_chars for part in path.parts):
        raise CodingRepositoryError("path_component_too_long")
    if any(part.casefold() in {x.casefold() for x in policy.blocked_directory_names} for part in path.parts[:-1]):
        raise CodingRepositoryError("blocked_directory:" + path.as_posix())
    return path.as_posix()


def _sensitive_path(relative_path: str) -> bool:
    parts = PurePosixPath(relative_path).parts
    lowered = [part.casefold() for part in parts]
    name = lowered[-1]
    if name in _SENSITIVE_FILENAMES or name.startswith(".env."):
        return True
    if name.endswith(_SENSITIVE_SUFFIXES):
        return True
    return (
        any(part in (".aws", ".gnupg", ".kube", ".ssh", "secrets") for part in lowered[:-1])
        or "credential" in name
        or "client_secret" in name
        or name.startswith("secret.")
        or name.startswith("secrets.")
    )


def contains_secret_material(text: str) -> bool:
    if _PRIVATE_KEY_RE.search(text) or _KNOWN_SECRET_RE.search(text):
        return True
    for match in _ASSIGNMENT_RE.finditer(text):
        value = match.group(3).strip().strip("\"'` ")
        lowered = value.casefold()
        if not value or any(marker in lowered for marker in _SAFE_VALUE_MARKERS):
            continue
        if len(value) >= 8:
            return True
    return False


def validate_generated_text(text: str, path: str, policy: CodingRuntimePolicy) -> int:
    if not isinstance(text, str):
        raise CodingRepositoryError("generated_content_must_be_text:" + path)
    try:
        encoded = text.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise CodingRepositoryError("generated_content_invalid_utf8:" + path) from exc
    if len(encoded) > policy.max_generated_file_bytes:
        raise CodingRepositoryError("generated_file_too_large:" + path)
    if "\x00" in text or any(
        (ord(char) < 32 and char not in "\t\r\n") or ord(char) == 127 or char in _BIDI_CONTROLS
        for char in text
    ):
        raise CodingRepositoryError("generated_content_has_binary_controls:" + path)
    if contains_secret_material(text):
        raise CodingRepositoryError("generated_secret_material_forbidden:" + path)
    return len(encoded)


@dataclass(frozen=True)
class FileSnapshot:
    path: str
    operation: str
    exists: bool
    sha256: str | None
    size_bytes: int
    content: str

    def model_context(self) -> dict[str, object]:
        return {
            "path": self.path,
            "operation": self.operation,
            "exists": self.exists,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "content": self.content,
        }

    def manifest_entry(self) -> dict[str, object]:
        return {
            "path": self.path,
            "operation": self.operation,
            "exists": self.exists,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "line_count": len(self.content.splitlines()),
        }


class ReadOnlyRepository:
    """Reads bounded UTF-8 source context without following links or writing files."""

    def __init__(self, root: str | os.PathLike[str], policy: CodingRuntimePolicy):
        raw_root = Path(root)
        if raw_root.is_symlink():
            raise CodingRepositoryError("repository_root_symlink_forbidden")
        if not raw_root.exists() or not raw_root.is_dir():
            raise CodingRepositoryError("repository_root_must_be_directory")
        self.root = raw_root.resolve(strict=True)
        self._root_device = self.root.stat().st_dev
        self.policy = policy

    def validate_target_path(self, raw_path: str) -> str:
        path = normalize_relative_path(raw_path, self.policy)
        if _sensitive_path(path):
            raise CodingRepositoryError("sensitive_path_forbidden:" + path)
        name = PurePosixPath(path).name
        suffix = PurePosixPath(path).suffix.casefold()
        if suffix not in self.policy.allowed_text_extensions and name not in self.policy.allowed_special_filenames:
            raise CodingRepositoryError("non_text_path_forbidden:" + path)
        self._reject_link_components(path)
        return path

    def _reject_link_components(self, relative_path: str) -> None:
        current = self.root
        for part in PurePosixPath(relative_path).parts:
            current = current / part
            if os.path.lexists(current):
                info = current.lstat()
                if stat.S_ISLNK(info.st_mode):
                    raise CodingRepositoryError("symlink_path_forbidden:" + relative_path)
                if info.st_dev != self._root_device:
                    raise CodingRepositoryError("mount_crossing_forbidden:" + relative_path)

    def _read_existing(self, relative_path: str) -> tuple[bytes, os.stat_result]:
        self._reject_link_components(relative_path)
        parts = PurePosixPath(relative_path).parts
        directory_flags = os.O_RDONLY
        directory_flags |= getattr(os, "O_DIRECTORY", 0)
        directory_flags |= getattr(os, "O_NOFOLLOW", 0)
        file_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        directory_descriptor = None
        try:
            directory_descriptor = os.open(self.root, directory_flags)
            for part in parts[:-1]:
                next_descriptor = os.open(part, directory_flags, dir_fd=directory_descriptor)
                os.close(directory_descriptor)
                directory_descriptor = next_descriptor
                directory_info = os.fstat(directory_descriptor)
                if not stat.S_ISDIR(directory_info.st_mode) or directory_info.st_dev != self._root_device:
                    raise CodingRepositoryError("unsafe_parent_directory:" + relative_path)
            descriptor = os.open(parts[-1], file_flags, dir_fd=directory_descriptor)
        except OSError as exc:
            raise CodingRepositoryError("file_open_rejected:" + relative_path) from exc
        finally:
            if directory_descriptor is not None:
                os.close(directory_descriptor)
        try:
            before = os.fstat(descriptor)
            info = before
            if not stat.S_ISREG(info.st_mode):
                raise CodingRepositoryError("non_regular_file_forbidden:" + relative_path)
            if info.st_dev != self._root_device:
                raise CodingRepositoryError("mount_crossing_forbidden:" + relative_path)
            if info.st_nlink != 1:
                raise CodingRepositoryError("hardlinked_file_forbidden:" + relative_path)
            if info.st_size > self.policy.max_file_bytes:
                raise CodingRepositoryError("file_too_large:" + relative_path)
            chunks: list[bytes] = []
            remaining = self.policy.max_file_bytes + 1
            while remaining > 0:
                chunk = os.read(descriptor, min(65_536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
            if len(data) > self.policy.max_file_bytes:
                raise CodingRepositoryError("file_too_large:" + relative_path)
            after = os.fstat(descriptor)
            identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            if identity_before != identity_after or len(data) != after.st_size:
                raise CodingRepositoryError("file_changed_while_reading:" + relative_path)
            return data, info
        finally:
            os.close(descriptor)

    def snapshot(self, raw_path: str, operation: str) -> FileSnapshot:
        if operation not in ("create", "update"):
            raise CodingRepositoryError("unsupported_file_operation")
        path = self.validate_target_path(raw_path)
        candidate = self.root.joinpath(*PurePosixPath(path).parts)
        exists = os.path.lexists(candidate)
        if operation == "create" and exists:
            raise CodingRepositoryError("create_target_already_exists:" + path)
        if operation == "update" and not exists:
            raise CodingRepositoryError("update_target_missing:" + path)
        if not exists:
            return FileSnapshot(path, operation, False, None, 0, "")
        data, _ = self._read_existing(path)
        if b"\x00" in data:
            raise CodingRepositoryError("binary_file_forbidden:" + path)
        try:
            content = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise CodingRepositoryError("non_utf8_file_forbidden:" + path) from exc
        if any(
            (ord(char) < 32 and char not in "\t\r\n") or ord(char) == 127 or char in _BIDI_CONTROLS
            for char in content
        ):
            raise CodingRepositoryError("binary_control_character_forbidden:" + path)
        if contains_secret_material(content):
            raise CodingRepositoryError("secret_material_in_context_forbidden:" + path)
        return FileSnapshot(path, operation, True, hashlib.sha256(data).hexdigest(), len(data), content)

    def collect(self, files: Iterable[dict[str, str]]) -> tuple[FileSnapshot, ...]:
        snapshots: list[FileSnapshot] = []
        seen: set[str] = set()
        total = 0
        for item in files:
            snapshot = self.snapshot(item["path"], item["operation"])
            folded = snapshot.path.casefold()
            if folded in seen:
                raise CodingRepositoryError("duplicate_planned_path:" + snapshot.path)
            seen.add(folded)
            total += snapshot.size_bytes
            if total > self.policy.max_total_context_bytes:
                raise CodingRepositoryError("total_context_too_large")
            snapshots.append(snapshot)
        return tuple(snapshots)

    def assert_unchanged(self, snapshots: Iterable[FileSnapshot]) -> None:
        for expected in snapshots:
            try:
                current = self.snapshot(expected.path, expected.operation)
            except CodingRepositoryError as exc:
                raise CodingRepositoryError("repository_changed_during_preview:" + expected.path) from exc
            if (current.exists, current.sha256, current.size_bytes) != (expected.exists, expected.sha256, expected.size_bytes):
                raise CodingRepositoryError("repository_changed_during_preview:" + expected.path)
