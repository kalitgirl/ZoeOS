"""Ephemeral, bounded storage for reviewed ZoeCode proposals."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from threading import RLock
from typing import Any, Callable
import hashlib
import json
import time

from .errors import CodingPreviewError


def _digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class PendingProposal:
    request_id: str
    preview_sha256: str
    created_at: int
    expires_at: int
    preview: dict[str, Any]


class CodingProposalStore:
    """Keep full proposal content in memory only until approval or expiry."""

    def __init__(self, *, ttl_seconds: int = 600, max_pending: int = 8, clock: Callable[[], float] = time.time):
        if not 30 <= ttl_seconds <= 3_600:
            raise CodingPreviewError("invalid_proposal_ttl")
        if not 1 <= max_pending <= 64:
            raise CodingPreviewError("invalid_max_pending_proposals")
        self._ttl = ttl_seconds
        self._max_pending = max_pending
        self._clock = clock
        self._items: dict[str, PendingProposal] = {}
        self._lock = RLock()

    def _purge(self, now: int) -> None:
        for request_id in [key for key, item in self._items.items() if item.expires_at < now]:
            self._items.pop(request_id, None)

    def put(self, preview: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(preview, Mapping):
            raise CodingPreviewError("proposal_preview_must_be_object")
        request_id = preview.get("request_id")
        if not isinstance(request_id, str) or not request_id.startswith("zoecode_"):
            raise CodingPreviewError("proposal_request_id_invalid")
        copied = deepcopy(dict(preview))
        digest = _digest(copied)
        now = int(self._clock())
        with self._lock:
            self._purge(now)
            existing = self._items.get(request_id)
            if existing is not None and existing.preview_sha256 != digest:
                raise CodingPreviewError("proposal_request_id_collision")
            if existing is None and len(self._items) >= self._max_pending:
                raise CodingPreviewError("too_many_pending_proposals")
            item = PendingProposal(request_id, digest, now, now + self._ttl, copied)
            self._items[request_id] = item
        return {
            "available": True,
            "request_id": request_id,
            "preview_sha256": digest,
            "expires_at": item.expires_at,
            "confirmation_required": True,
        }

    def claim(self, request_id: str) -> dict[str, Any]:
        if not isinstance(request_id, str) or not request_id.startswith("zoecode_"):
            raise CodingPreviewError("proposal_request_id_invalid")
        now = int(self._clock())
        with self._lock:
            self._purge(now)
            item = self._items.pop(request_id, None)
            if item is None:
                raise CodingPreviewError("proposal_not_found_or_expired")
            return deepcopy(item.preview)

    def count(self) -> int:
        now = int(self._clock())
        with self._lock:
            self._purge(now)
            return len(self._items)
