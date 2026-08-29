from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import base64
import hashlib
import json
import os
import re
import shutil
import time

from .attachment_context import build_attachment_context


_ATTACHMENT_ID = re.compile(r"^[A-Za-z0-9_-]{8,96}$")
_ALLOWED_SLOTS = {"source", "target_reference"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatAttachmentStager:
    """Chunked, conversation-scoped attachment staging for the ZoeOS ChatBox.

    Browser uploads are deliberately split into sub-megabyte JSON requests so
    the existing local server request limit stays small. Completed files are
    SHA-256 hashed and materialised only inside the configured staging root.
    """

    def __init__(self, root: str | os.PathLike = ".zoeos_runtime/chat_attachments", *, max_bytes: int = 64 * 1024 * 1024):
        self.root = Path(root)
        self.max_bytes = int(max_bytes)

    def _id(self, value: object) -> str:
        attachment_id = str(value or "").strip()
        if not _ATTACHMENT_ID.fullmatch(attachment_id):
            raise ValueError("invalid_attachment_id")
        return attachment_id

    def _paths(self, attachment_id: str) -> tuple[Path, Path, Path]:
        base = self.root / attachment_id
        return base.with_suffix(".upload"), base.with_suffix(".json"), base

    @staticmethod
    def _safe_filename(value: object) -> str:
        filename = Path(str(value or "attachment.bin")).name.strip() or "attachment.bin"
        return filename[:180]

    def cleanup_stale(self, *, max_age_seconds: int = 6 * 60 * 60) -> int:
        if not self.root.exists():
            return 0
        cutoff = time.time() - max_age_seconds
        removed = 0
        for path in self.root.iterdir():
            try:
                if path.stat().st_mtime < cutoff:
                    if path.is_dir():
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        path.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                continue
        return removed

    def begin(self, payload: dict) -> dict:
        self.cleanup_stale()
        attachment_id = self._id(payload.get("attachment_id"))
        filename = self._safe_filename(payload.get("filename"))
        media_type = str(payload.get("media_type") or "application/octet-stream")[:120]
        slot = str(payload.get("slot") or "source")
        if slot not in _ALLOWED_SLOTS:
            raise ValueError("invalid_attachment_slot")
        size_bytes = int(payload.get("size_bytes") or 0)
        if size_bytes <= 0:
            raise ValueError("attachment_size_required")
        if size_bytes > self.max_bytes:
            raise ValueError("attachment_too_large")

        upload_path, meta_path, _ = self._paths(attachment_id)
        self.root.mkdir(parents=True, exist_ok=True)
        upload_path.unlink(missing_ok=True)
        metadata = {
            "schema_version": 1,
            "attachment_id": attachment_id,
            "filename": filename,
            "media_type": media_type,
            "slot": slot,
            "size_bytes": size_bytes,
            "received_bytes": 0,
            "next_chunk_index": 0,
            "created_at": _now(),
            "state": "uploading",
        }
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        upload_path.touch()
        return {"ok": True, "attachment": metadata}

    def _read_meta(self, attachment_id: str) -> tuple[dict, Path, Path]:
        upload_path, meta_path, _ = self._paths(attachment_id)
        if not meta_path.exists() or not upload_path.exists():
            raise ValueError("attachment_upload_not_started")
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        return metadata, upload_path, meta_path

    def chunk(self, payload: dict) -> dict:
        attachment_id = self._id(payload.get("attachment_id"))
        metadata, upload_path, meta_path = self._read_meta(attachment_id)
        index = int(payload.get("chunk_index") if payload.get("chunk_index") is not None else -1)
        if index != int(metadata.get("next_chunk_index", 0)):
            raise ValueError("attachment_chunk_out_of_order")
        encoded = str(payload.get("data_base64") or "")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise ValueError("invalid_attachment_chunk") from exc
        if not raw:
            raise ValueError("empty_attachment_chunk")
        received = int(metadata.get("received_bytes", 0)) + len(raw)
        expected = int(metadata["size_bytes"])
        if received > expected or received > self.max_bytes:
            raise ValueError("attachment_size_exceeded")
        with upload_path.open("ab") as handle:
            handle.write(raw)
        metadata["received_bytes"] = received
        metadata["next_chunk_index"] = index + 1
        metadata["updated_at"] = _now()
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "ok": True,
            "attachment_id": attachment_id,
            "received_bytes": received,
            "size_bytes": expected,
            "progress": round(received / expected, 4),
        }

    def commit(self, payload: dict) -> dict:
        attachment_id = self._id(payload.get("attachment_id"))
        metadata, upload_path, meta_path = self._read_meta(attachment_id)
        expected = int(metadata["size_bytes"])
        actual = upload_path.stat().st_size
        if actual != expected or int(metadata.get("received_bytes", 0)) != expected:
            raise ValueError("attachment_incomplete")

        digest = hashlib.sha256(upload_path.read_bytes()).hexdigest()
        expected_hash = str(payload.get("sha256") or "").strip().lower()
        if expected_hash and expected_hash != digest:
            raise ValueError("attachment_checksum_mismatch")

        suffix = Path(metadata["filename"]).suffix.lower()[:16]
        final_path = self.root / f"{attachment_id}{suffix}"
        final_path.unlink(missing_ok=True)
        upload_path.replace(final_path)
        content = final_path.read_bytes()
        context = build_attachment_context(
            metadata["filename"],
            content,
            metadata.get("media_type"),
            purpose="voice_generation_input",
            persistence="conversation",
            extracted_metadata={"slot": metadata["slot"]},
        )
        metadata.update({
            "state": "ready",
            "sha256": digest,
            "category": context.category,
            "path": str(final_path.resolve()),
            "committed_at": _now(),
        })
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "ok": True,
            "attachment": {
                **metadata,
                "context": context.to_dict(),
            },
        }

    def cancel(self, payload: dict) -> dict:
        attachment_id = self._id(payload.get("attachment_id"))
        upload_path, meta_path, _ = self._paths(attachment_id)
        removed = False
        candidates = [upload_path, meta_path]
        if meta_path.exists():
            try:
                metadata = json.loads(meta_path.read_text(encoding="utf-8"))
                final = metadata.get("path")
                if final:
                    final_path = Path(final)
                    if self.root.resolve() in final_path.resolve().parents:
                        candidates.append(final_path)
            except Exception:
                pass
        for path in candidates:
            try:
                if path.exists():
                    path.unlink()
                    removed = True
            except OSError:
                pass
        return {"ok": True, "attachment_id": attachment_id, "removed": removed}

    def handle(self, event_type: str, payload: dict) -> dict:
        handlers = {
            "attachment_begin": self.begin,
            "attachment_chunk": self.chunk,
            "attachment_commit": self.commit,
            "attachment_cancel": self.cancel,
        }
        handler = handlers.get(event_type)
        if handler is None:
            raise ValueError("unsupported_attachment_event")
        return handler(dict(payload or {}))
