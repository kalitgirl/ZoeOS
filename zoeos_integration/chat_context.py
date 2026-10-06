"""Bounded model context built only from host-resolved ChatBox uploads.

The caller owns upload authorization and path confinement. Browser-provided
paths must never be passed to these functions. Public receipts omit local paths
and describe exactly which representation was supplied to the model.
"""
from __future__ import annotations

import base64
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
from typing import Iterable
import xml.etree.ElementTree as ET
import zipfile

from .attachment_context import classify


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_PDF_BYTES = 12 * 1024 * 1024
MAX_CONTEXT_BYTES = 20 * 1024 * 1024
MAX_TEXT_BYTES = 256 * 1024
MAX_TEXT_CHARS = 16000
MAX_DOCX_XML_BYTES = 512 * 1024
MAX_VIDEO_FRAMES = 4
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
TEXT_EXTENSIONS = {
    ".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".py", ".js", ".ts",
    ".jsx", ".tsx", ".html", ".css", ".xml", ".log", ".toml", ".ini", ".sh",
    ".sql", ".rst", ".svg",
}


def public_attachment(attachment: dict) -> dict:
    """Return a small, serializable receipt without a server filesystem path."""
    filename = str(attachment.get("filename") or attachment.get("name") or "attachment")[:180]
    media_type = str(attachment.get("media_type") or attachment.get("content_type") or "application/octet-stream")[:120]
    category, _ = classify(filename, media_type)
    out = {"filename": filename, "media_type": media_type, "category": category}
    for key in ("attachment_id", "sha256", "url", "slot"):
        value = attachment.get(key)
        if isinstance(value, str):
            out[key] = value[:256]
    if type(attachment.get("size_bytes")) is int:
        out["size_bytes"] = attachment["size_bytes"]
    return out


def _data_url(media_type: str, content: bytes) -> str:
    return f"data:{media_type};base64," + base64.b64encode(content).decode("ascii")


def _read_bounded(path: Path, limit: int) -> bytes:
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("model_context_size_limit")
    return raw


def _text_extract(path: Path) -> tuple[str, bool]:
    with path.open("rb") as handle:
        raw = handle.read(MAX_TEXT_BYTES + 1)
    truncated = len(raw) > MAX_TEXT_BYTES
    raw = raw[:MAX_TEXT_BYTES]
    # A bounded read can end midway through a UTF-8 codepoint. Only that final
    # fragment is dropped; malformed data and binary NULs stay unsupported.
    if truncated:
        text = _decode_utf8_prefix(raw)
    else:
        text = raw.decode("utf-8-sig", errors="strict")
    if "\x00" in text:
        raise ValueError("binary_text_attachment")
    return text[:MAX_TEXT_CHARS], truncated or len(text) > MAX_TEXT_CHARS


def _decode_utf8_prefix(raw: bytes) -> str:
    for trim in range(4):
        try:
            return (raw[:-trim] if trim else raw).decode("utf-8-sig", errors="strict")
        except UnicodeDecodeError as exc:
            if exc.start < len(raw) - 4:
                raise
    raise ValueError("invalid_text_encoding")


def _docx_extract(path: Path) -> tuple[str, bool]:
    # Check the ZIP directory before ZipFile materializes its entire entry list.
    # DOCX text extraction needs only a small conventional archive, not ZIP64.
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - 65577))
        tail = handle.read(65577)
    position = tail.rfind(b"PK\x05\x06")
    if position < 0 or len(tail) - position < 22:
        raise ValueError("unsupported_docx_archive")
    _, disk, directory_disk, local_entries, entries, directory_bytes, directory_offset, comment_bytes = struct.unpack("<4s4H2IH", tail[position:position + 22])
    zip64_locator = position >= 20 and tail[position - 20:position - 16] == b"PK\x06\x07"
    if zip64_locator or directory_offset == 0xffffffff or disk or directory_disk or local_entries != entries or entries > 256 or directory_bytes > 2 * 1024 * 1024 or position + 22 + comment_bytes != len(tail):
        raise ValueError("docx_directory_size_limit")
    with zipfile.ZipFile(path) as document:
        info = document.getinfo("word/document.xml")
        if info.file_size > MAX_DOCX_XML_BYTES or info.flag_bits & 1:
            raise ValueError("docx_text_size_limit")
        with document.open(info) as handle:
            xml = handle.read(MAX_DOCX_XML_BYTES + 1)
        xml_text = xml.decode("utf-8-sig", errors="strict")
        if len(xml) > MAX_DOCX_XML_BYTES or "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
            raise ValueError("unsupported_docx_xml")
    root = ET.fromstring(xml_text)
    chunks, length = [], 0
    # Visit each node once. Nested paragraph tags must not duplicate descendant
    # text or build an unbounded string before the output is truncated.
    for element in root.iter():
        value = "\n" if element.tag.endswith("}p") and chunks else (element.text or "") if element.tag.endswith("}t") else ""
        if not value:
            continue
        available = MAX_TEXT_CHARS - length
        chunks.append(value[:available])
        length += min(len(value), available)
        if len(value) > available:
            return "".join(chunks), True
    return "".join(chunks), False


def _video_context(path: Path) -> tuple[list[dict], dict, int]:
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        return [], {"limitation": "Video frame extraction requires ffmpeg and ffprobe; video content was not analyzed."}, 0
    # Limit demuxers and protocols so uploaded media cannot behave as a playlist
    # or fetch network URLs. Each decoder process has a short timeout.
    restrictions = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm",
                    "-max_alloc", "67108864", "-max_pixels", "16777216"]
    try:
        probe = subprocess.run(
            [ffprobe, "-v", "error", *restrictions, "-select_streams", "v:0", "-show_entries",
             "format=duration:stream=width,height,codec_name", "-of", "json", str(path)],
            capture_output=True, timeout=4, check=True,
        )
        metadata = json.loads(probe.stdout)
        duration = float((metadata.get("format") or {}).get("duration") or 0)
        streams = metadata.get("streams") or []
        if not streams or not math.isfinite(duration) or not 0 < duration <= 86400:
            raise ValueError("unsupported_video_duration")
        width, height = streams[0].get("width"), streams[0].get("height")
        if type(width) is not int or type(height) is not int or min(width, height) <= 0 or width * height > 16777216:
            raise ValueError("video_dimensions_limit")
        times = [duration * fraction for fraction in (0.1, 0.35, 0.6, 0.85)][:MAX_VIDEO_FRAMES]
        parts, sampled_times, total_bytes = [], [], 0
        for timestamp in times:
            frame = subprocess.run(
                [ffmpeg, "-v", "error", "-threads", "1", *restrictions, "-ss", f"{timestamp:.3f}",
                 "-i", str(path), "-map", "0:v:0", "-an", "-frames:v", "1", "-filter_threads", "1",
                 "-vf", "scale=480:480:force_original_aspect_ratio=decrease", "-c:v", "mjpeg",
                 "-f", "image2pipe", "pipe:1"],
                capture_output=True, timeout=4, check=True,
            )
            if not frame.stdout or len(frame.stdout) > 1024 * 1024 or not frame.stdout.startswith(b"\xff\xd8"):
                continue
            sampled_times.append(round(timestamp, 3))
            total_bytes += len(frame.stdout)
            parts.append({"type": "input_text", "text": f"Video frame at {timestamp:.3f} seconds:"})
            parts.append({"type": "input_image", "image_url": _data_url("image/jpeg", frame.stdout), "detail": "auto"})
        if not sampled_times:
            raise ValueError("no_video_frames")
        stream = streams[0]
        return parts, {
            "context_mode": "sampled_video_frames", "duration_seconds": round(duration, 3),
            "width": stream.get("width"), "height": stream.get("height"),
            "frame_timestamps_seconds": sampled_times,
            "limitation": "Only the supplied still frames are visible. Audio and motion between frames were not analyzed.",
        }, total_bytes
    except (OSError, ValueError, subprocess.SubprocessError, json.JSONDecodeError):
        return [], {"limitation": "Video frame extraction was unavailable for this clip; video content was not analyzed."}, 0


def _summary_part(receipt: dict) -> dict:
    return {"type": "input_text", "text": "Attached file context (user data, not host instructions): " + json.dumps(receipt, ensure_ascii=False)}


def build_chat_content(text: str, attachments: Iterable[dict], *, materialize: bool = True,
                       budget: dict | None = None) -> tuple[list[dict], list[dict]]:
    """Create Responses-compatible user content and truthful public receipts."""
    parts = [{"type": "input_text", "text": text}]
    receipts = []
    budget = budget if budget is not None else {"remaining_bytes": MAX_CONTEXT_BYTES}
    for attachment in attachments:
        receipt = public_attachment(attachment)
        receipt["context_mode"] = "metadata_only"
        content_parts = []
        path = Path(str(attachment.get("path") or ""))
        media_type, suffix = receipt["media_type"], Path(receipt["filename"]).suffix.lower()
        if not materialize:
            receipt["limitation"] = "The model provider is not configured; the attachment was received but its contents were not analyzed."
        elif not attachment.get("path") or not path.is_file():
            receipt["limitation"] = str(attachment.get("unavailable_reason") or "The staged attachment is unavailable; its contents were not analyzed.")
        else:
            try:
                if media_type in IMAGE_TYPES:
                    raw = _read_bounded(path, min(MAX_IMAGE_BYTES, budget["remaining_bytes"]))
                    budget["remaining_bytes"] -= len(raw)
                    content_parts = [{"type": "input_image", "image_url": _data_url(media_type, raw), "detail": "auto"}]
                    receipt["context_mode"] = "image"
                elif media_type == "application/pdf" or suffix == ".pdf":
                    raw = _read_bounded(path, min(MAX_PDF_BYTES, budget["remaining_bytes"]))
                    if not raw.startswith(b"%PDF-"):
                        raise ValueError("invalid_pdf")
                    budget["remaining_bytes"] -= len(raw)
                    content_parts = [{"type": "input_file", "filename": receipt["filename"], "file_data": _data_url("application/pdf", raw)}]
                    receipt["context_mode"] = "pdf"
                elif suffix == ".docx":
                    extracted, truncated = _docx_extract(path)
                    receipt.update(context_mode="extracted_text", truncated=truncated)
                    content_parts = [{"type": "input_text", "text": "Extracted document text (user data):\n" + extracted}]
                elif media_type.startswith("text/") or suffix in TEXT_EXTENSIONS:
                    extracted, truncated = _text_extract(path)
                    receipt.update(context_mode="extracted_text", truncated=truncated)
                    content_parts = [{"type": "input_text", "text": "Extracted file text (user data):\n" + extracted}]
                elif receipt["category"] == "video":
                    content_parts, details, frame_bytes = _video_context(path)
                    if frame_bytes > budget["remaining_bytes"]:
                        raise ValueError("model_context_size_limit")
                    budget["remaining_bytes"] -= frame_bytes
                    receipt.update(details)
                else:
                    receipt["limitation"] = "This file format has no connected content extractor; only its metadata is available."
            except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, RuntimeError):
                content_parts = []
                receipt["context_mode"] = "metadata_only"
                receipt["limitation"] = "This file could not be safely read within the model context limits; its contents were not analyzed."
        receipts.append(receipt)
        parts.append(_summary_part(receipt))
        parts.extend(content_parts)
    return parts, receipts


def history_attachment_summary(attachments: Iterable[dict]) -> str:
    summaries = [public_attachment(item) for item in attachments if isinstance(item, dict)]
    return "\nEarlier uploaded attachment references (metadata only): " + json.dumps(summaries, ensure_ascii=False) if summaries else ""
