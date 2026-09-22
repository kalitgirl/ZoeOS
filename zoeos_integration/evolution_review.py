"""Read-only owner-review packets for prepared ZoeOS Evolution changes.

The packet is display evidence only. It summarizes the exact retained
preparation, edit hashes and trusted-test coverage without exposing edit content,
approval material, test output or any execution authority. The coordinator adds
an explicit fingerprint confirmation gate before delegating to the existing
owner-approved ZoeCode apply path.
"""
from __future__ import annotations

from copy import deepcopy
import hmac
from threading import RLock
import time
from typing import Any, Mapping

from skills.evolution.safe_evolution_proposal_engine import fingerprint


SCHEMA = "zoeos.evolution-owner-review.v1"
PREPARED_SCHEMA = "zoeos.evolution-prepared-executor-binding.v1"
MAX_REVIEW_EDITS = 64
MAX_REVIEW_TESTS = 64


class EvolutionOwnerReviewError(ValueError):
    pass


def _require(condition: bool, reason: str) -> None:
    if not condition:
        raise EvolutionOwnerReviewError(reason)


class EvolutionOwnerReviewPacket:
    """Build and replay-verify the exact owner-facing prepared-change summary."""

    @classmethod
    def build(cls, binding: Mapping[str, Any], preview: Mapping[str, Any]) -> dict[str, Any]:
        _require(isinstance(binding, Mapping) and binding.get("schema") == PREPARED_SCHEMA,
                 "evolution_owner_review_prepared_binding_required")
        _require(isinstance(preview, Mapping), "evolution_owner_review_preview_required")
        preparation = binding.get("preparation")
        proposal = binding.get("proposal")
        _require(isinstance(preparation, Mapping) and isinstance(proposal, Mapping),
                 "evolution_owner_review_preparation_invalid")
        selected = proposal.get("selected_candidate")
        context = proposal.get("context")
        _require(isinstance(selected, Mapping) and isinstance(context, Mapping),
                 "evolution_owner_review_proposal_invalid")

        request_id = preview.get("request_id")
        host_apply = preview.get("host_apply")
        stored_preview_sha256 = host_apply.get("preview_sha256") if isinstance(host_apply, Mapping) else None
        expires_at = host_apply.get("expires_at") if isinstance(host_apply, Mapping) else None
        _require(isinstance(request_id, str) and request_id.startswith("zoecode_"),
                 "evolution_owner_review_request_invalid")
        _require(isinstance(stored_preview_sha256, str) and len(stored_preview_sha256) == 64,
                 "evolution_owner_review_stored_preview_invalid")
        _require(isinstance(expires_at, int) and not isinstance(expires_at, bool),
                 "evolution_owner_review_expiry_invalid")

        preparation_fingerprint = preparation.get("preparation_fingerprint")
        proposal_fingerprint = proposal.get("evolution_proposal_fingerprint")
        journal_fingerprint = preparation.get("journal_fingerprint")
        source_snapshot = context.get("source_snapshot")
        source_fingerprint = source_snapshot.get("fingerprint") if isinstance(source_snapshot, Mapping) else None
        test_registry_fingerprint = binding.get("test_registry_fingerprint")
        for value in (preparation_fingerprint, proposal_fingerprint, journal_fingerprint,
                      source_fingerprint, test_registry_fingerprint):
            _require(isinstance(value, str) and len(value) == 64,
                     "evolution_owner_review_lineage_invalid")

        edits = preview.get("proposed_edits")
        _require(isinstance(edits, list) and 1 <= len(edits) <= MAX_REVIEW_EDITS,
                 "evolution_owner_review_edits_invalid")
        edit_summary: list[dict[str, Any]] = []
        seen_paths: set[str] = set()
        for row in edits:
            _require(isinstance(row, Mapping), "evolution_owner_review_edit_invalid")
            path = row.get("path")
            operation = row.get("operation")
            base_sha256 = row.get("base_sha256")
            proposed_sha256 = row.get("proposed_sha256")
            size_bytes = row.get("size_bytes")
            _require(isinstance(path, str) and path and path not in seen_paths,
                     "evolution_owner_review_edit_invalid")
            _require(operation in {"create", "update"}, "evolution_owner_review_edit_invalid")
            _require((base_sha256 is None if operation == "create" else
                      isinstance(base_sha256, str) and len(base_sha256) == 64),
                     "evolution_owner_review_edit_invalid")
            _require(isinstance(proposed_sha256, str) and len(proposed_sha256) == 64,
                     "evolution_owner_review_edit_invalid")
            _require(isinstance(size_bytes, int) and not isinstance(size_bytes, bool) and size_bytes >= 0,
                     "evolution_owner_review_edit_invalid")
            seen_paths.add(path)
            edit_summary.append({
                "path": path,
                "operation": operation,
                "base_sha256": base_sha256,
                "proposed_sha256": proposed_sha256,
                "size_bytes": size_bytes,
            })

        tests = preview.get("test_preview")
        _require(isinstance(tests, list) and 1 <= len(tests) <= MAX_REVIEW_TESTS,
                 "evolution_owner_review_tests_invalid")
        preview_test_ids: list[str] = []
        for row in tests:
            _require(isinstance(row, Mapping) and isinstance(row.get("test_id"), str),
                     "evolution_owner_review_test_invalid")
            _require(row.get("execution_performed") is False,
                     "evolution_owner_review_test_execution_claim_invalid")
            preview_test_ids.append(row["test_id"])
        _require(len(preview_test_ids) == len(set(preview_test_ids)),
                 "evolution_owner_review_duplicate_test")

        requirements = selected.get("required_tests")
        mapping = binding.get("required_test_bindings")
        _require(isinstance(requirements, list) and requirements and isinstance(mapping, Mapping),
                 "evolution_owner_review_coverage_invalid")
        _require(set(mapping) == set(requirements), "evolution_owner_review_coverage_invalid")
        coverage: list[dict[str, Any]] = []
        preview_test_set = set(preview_test_ids)
        for requirement in requirements:
            ids = mapping.get(requirement)
            _require(isinstance(requirement, str) and isinstance(ids, list) and ids,
                     "evolution_owner_review_coverage_invalid")
            _require(all(isinstance(item, str) and item for item in ids),
                     "evolution_owner_review_coverage_invalid")
            trusted = sorted(ids)
            present = sorted(preview_test_set.intersection(trusted))
            _require(present == trusted, "evolution_owner_review_required_test_missing")
            coverage.append({
                "requirement": requirement,
                "trusted_test_ids": trusted,
                "preview_test_ids": present,
                "coverage_complete": True,
                "execution_state": "declared_trusted_not_executed",
            })

        candidate_id = selected.get("candidate_id")
        title = selected.get("title")
        summary = selected.get("summary")
        rollback = selected.get("rollback_plan")
        _require(all(isinstance(value, str) and value for value in
                     (candidate_id, title, summary, rollback)),
                 "evolution_owner_review_candidate_invalid")
        repository = binding.get("repository")
        baseline = binding.get("baseline_commit_sha")
        _require(isinstance(repository, str) and repository and
                 isinstance(baseline, str) and len(baseline) == 40,
                 "evolution_owner_review_repository_invalid")

        packet: dict[str, Any] = {
            "schema": SCHEMA,
            "review_state": "ready_for_owner_review",
            "request_id": request_id,
            "stored_preview_sha256": stored_preview_sha256,
            "expires_at": expires_at,
            "repository": repository,
            "baseline_commit_sha": baseline,
            "candidate": {
                "candidate_id": candidate_id,
                "title": title,
                "summary": summary,
                "rollback_plan": rollback,
            },
            "lineage": {
                "preparation_fingerprint": preparation_fingerprint,
                "proposal_fingerprint": proposal_fingerprint,
                "journal_fingerprint": journal_fingerprint,
                "source_snapshot_fingerprint": source_fingerprint,
                "test_registry_fingerprint": test_registry_fingerprint,
            },
            "proposed_edits": edit_summary,
            "trusted_test_coverage": coverage,
            "preview_test_ids": sorted(preview_test_ids),
            "test_execution_performed": False,
            "content_included": False,
            "authority": {
                "may_approve": False,
                "may_execute": False,
                "may_edit_source": False,
                "may_commit": False,
                "may_push": False,
                "may_merge": False,
                "may_deploy": False,
                "may_promote": False,
                "may_write_learning": False,
            },
        }
        packet["review_fingerprint"] = fingerprint(packet)
        return packet

    @classmethod
    def verify(cls, packet: Mapping[str, Any], binding: Mapping[str, Any],
               preview: Mapping[str, Any]) -> bool:
        if not isinstance(packet, Mapping):
            return False
        try:
            expected = cls.build(binding, preview)
        except (EvolutionOwnerReviewError, KeyError, TypeError, RecursionError, OverflowError):
            return False
        return deepcopy(dict(packet)) == expected


class EvolutionOwnerReviewCoordinator:
    """Add a one-time owner review fingerprint gate ahead of ZoeCode apply.

    This wrapper does not gain new execution authority. It delegates preview and
    apply to the existing trusted host, retains only bounded fingerprints and
    expiry metadata, and requires the owner to confirm the exact review packet.
    """

    def __init__(self, host: Any, *, max_pending: int = 8, clock=time.time):
        _require(isinstance(max_pending, int) and not isinstance(max_pending, bool)
                 and 1 <= max_pending <= 64, "evolution_owner_review_pending_limit_invalid")
        self.host = host
        self.max_pending = max_pending
        self._clock = clock
        self._pending: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    def _purge(self) -> None:
        now = int(self._clock())
        for request_id in [key for key, item in self._pending.items()
                           if item["expires_at"] < now]:
            self._pending.pop(request_id, None)

    def preview(self, preparation: dict[str, Any], *, repository: str,
                declared_paths: list[str] | None = None) -> dict[str, Any]:
        preview = self.host.preview_prepared_evolution(
            preparation, repository=repository, declared_paths=declared_paths,
        )
        binding = preview.get("evolution_binding")
        packet = EvolutionOwnerReviewPacket.build(binding, preview)
        _require(EvolutionOwnerReviewPacket.verify(packet, binding, preview),
                 "evolution_owner_review_packet_invalid")
        with self._lock:
            self._purge()
            request_id = packet["request_id"]
            existing = self._pending.get(request_id)
            record = {
                "review_fingerprint": packet["review_fingerprint"],
                "stored_preview_sha256": packet["stored_preview_sha256"],
                "expires_at": packet["expires_at"],
            }
            if existing is not None:
                _require(existing == record, "evolution_owner_review_request_collision")
            else:
                _require(len(self._pending) < self.max_pending,
                         "evolution_owner_review_pending_limit")
                self._pending[request_id] = record
        result = deepcopy(preview)
        result["evolution_owner_review"] = packet
        return result

    def apply(self, request_id: str, *, review_fingerprint: str,
              confirmed: bool) -> dict[str, Any]:
        _require(confirmed is True, "explicit_owner_review_confirmation_required")
        _require(isinstance(request_id, str) and request_id.startswith("zoecode_"),
                 "evolution_owner_review_request_invalid")
        _require(isinstance(review_fingerprint, str) and len(review_fingerprint) == 64,
                 "evolution_owner_review_fingerprint_invalid")
        with self._lock:
            self._purge()
            record = self._pending.get(request_id)
            _require(record is not None, "evolution_owner_review_not_found_or_expired")
            _require(hmac.compare_digest(record["review_fingerprint"], review_fingerprint),
                     "evolution_owner_review_fingerprint_mismatch")
            self._pending.pop(request_id, None)
        return self.host.apply(request_id, confirmed=True)

    def pending_count(self) -> int:
        with self._lock:
            self._purge()
            return len(self._pending)
