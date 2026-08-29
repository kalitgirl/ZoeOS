from __future__ import annotations

from pathlib import Path, PurePosixPath
import binascii
import io
import shutil
import struct
import zipfile
import zlib

_LOCAL = 0x04034B50
_CENTRAL = 0x02014B50
_EOCD = 0x06054B50
_HEADER = struct.Struct("<IHHHHHIIIHH")


class PackageRepairError(RuntimeError):
    pass


def _safe_target(root: Path, name: str) -> Path:
    normalized = name.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if pure.is_absolute() or ".." in pure.parts:
        raise PackageRepairError("voicegen_module_archive_path_escape")
    target = (root / Path(*pure.parts)).resolve()
    resolved_root = root.resolve()
    if target != resolved_root and resolved_root not in target.parents:
        raise PackageRepairError("voicegen_module_archive_path_escape")
    return target


def _write_member(root: Path, name: str, payload: bytes) -> None:
    target = _safe_target(root, name)
    if name.endswith("/"):
        target.mkdir(parents=True, exist_ok=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)


def _extract_standard_zip(data: bytes, root: Path) -> int:
    count = 0
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise PackageRepairError(f"voicegen_module_zip_crc_failure:{bad}")
        for member in zf.infolist():
            if member.is_dir():
                _write_member(root, member.filename, b"")
            else:
                _write_member(root, member.filename, zf.read(member))
            count += 1
    if count == 0:
        raise PackageRepairError("voicegen_module_archive_empty")
    return count


def _extract_local_header_stream(data: bytes, root: Path) -> int:
    """Recover complete ZIP local-file records when the central directory is absent.

    This deliberately supports only self-contained, non-encrypted records whose
    sizes and CRC are present in each local header. It never guesses missing file
    contents and rejects data-descriptor records, unsupported compression,
    malformed names, CRC mismatches, and path escapes.
    """
    offset = 0
    count = 0
    length = len(data)
    while offset < length:
        if length - offset < 4:
            if data[offset:].strip(b"\x00"):
                raise PackageRepairError("voicegen_module_archive_trailing_bytes")
            break
        signature = int.from_bytes(data[offset:offset + 4], "little")
        if signature in {_CENTRAL, _EOCD}:
            break
        if signature != _LOCAL:
            raise PackageRepairError(f"voicegen_module_local_header_signature_invalid:{offset}")
        if length - offset < _HEADER.size:
            raise PackageRepairError("voicegen_module_local_header_truncated")
        (
            _sig,
            _version_needed,
            flags,
            method,
            _mtime,
            _mdate,
            crc_expected,
            compressed_size,
            uncompressed_size,
            name_length,
            extra_length,
        ) = _HEADER.unpack_from(data, offset)
        if flags & 0x1:
            raise PackageRepairError("voicegen_module_encrypted_member_rejected")
        if flags & 0x8:
            raise PackageRepairError("voicegen_module_data_descriptor_rejected")
        if method not in {0, 8}:
            raise PackageRepairError(f"voicegen_module_compression_unsupported:{method}")

        header_end = offset + _HEADER.size
        name_end = header_end + name_length
        extra_end = name_end + extra_length
        data_end = extra_end + compressed_size
        if data_end > length:
            raise PackageRepairError("voicegen_module_member_truncated")
        name_bytes = data[header_end:name_end]
        encoding = "utf-8" if flags & 0x800 else "cp437"
        try:
            name = name_bytes.decode(encoding)
        except UnicodeDecodeError as exc:
            raise PackageRepairError("voicegen_module_member_name_invalid") from exc
        if not name:
            raise PackageRepairError("voicegen_module_member_name_empty")

        compressed = data[extra_end:data_end]
        if method == 0:
            payload = compressed
        else:
            try:
                payload = zlib.decompress(compressed, -15)
            except zlib.error as exc:
                raise PackageRepairError(f"voicegen_module_deflate_invalid:{name}") from exc
        if len(payload) != uncompressed_size:
            raise PackageRepairError(f"voicegen_module_member_size_mismatch:{name}")
        crc_actual = binascii.crc32(payload) & 0xFFFFFFFF
        if crc_actual != crc_expected:
            raise PackageRepairError(f"voicegen_module_member_crc_mismatch:{name}")

        _write_member(root, name, payload)
        count += 1
        offset = data_end

    if count == 0:
        raise PackageRepairError("voicegen_module_no_recoverable_local_records")
    return count


def extract_verified_package(data: bytes, root: Path) -> dict:
    """Extract a verified package payload and report whether repair was needed."""
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)
    try:
        count = _extract_standard_zip(data, root)
        return {"mode": "zip", "member_count": count}
    except zipfile.BadZipFile:
        shutil.rmtree(root, ignore_errors=True)
        root.mkdir(parents=True, exist_ok=True)
        count = _extract_local_header_stream(data, root)
        return {"mode": "zip_local_header_stream_repair", "member_count": count}
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
