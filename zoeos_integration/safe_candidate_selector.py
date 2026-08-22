from __future__ import annotations
import hashlib
import json


class SafeCandidateSelectorError(ValueError):
    pass


def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


class SafeCandidateSelector:
    """Select one deterministic lowest-risk candidate from a verified candidate set."""

    @staticmethod
    def verify_candidate(candidate, *, accepted):
        value = dict(candidate or {})
        fp = str(value.get("candidate_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("candidate_fingerprint", None)

        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("accepted") is not accepted:
            return False
        if accepted and value.get("rejection_reasons"):
            return False
        if not value.get("candidate_id"):
            return False
        if not value.get("files") or not value.get("tests") or not value.get("rollback"):
            return False
        if value.get("reversible") is not True:
            return False
        return True

    @classmethod
    def verify_candidate_set(cls, candidate_set):
        value = dict(candidate_set or {})
        fp = str(value.get("validated_candidate_set_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("validated_candidate_set_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_validated_candidate_set":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("validation_only") is not True:
            return False
        if value.get("selection_ready") is not True:
            return False

        accepted = list(value.get("accepted_candidates") or [])
        rejected = list(value.get("rejected_candidates") or [])
        if value.get("accepted_count") != len(accepted):
            return False
        if value.get("rejected_count") != len(rejected):
            return False
        if not accepted:
            return False
        if any(not cls.verify_candidate(c, accepted=True) for c in accepted):
            return False
        if any(not cls.verify_candidate(c, accepted=False) for c in rejected):
            return False

        return all(
            value.get(key) is False
            for key in (
                "execution_authorized",
                "repository_mutation_authorized",
                "network_authorized",
                "project_command_authorized",
                "push_authorized",
                "merge_authorized",
                "release_authorized",
                "promotion_authorized",
            )
        )

    @staticmethod
    def _risk(candidate):
        files = len(candidate.get("files") or [])
        tests = len(candidate.get("tests") or [])
        rules = len(candidate.get("rules_applied") or [])
        title_len = len(str(candidate.get("title") or ""))
        intent_len = len(str(candidate.get("intent") or ""))

        return (
            files * 10 + tests * 3 + max(0, 3 - rules),
            files,
            tests,
            title_len + intent_len,
            str(candidate.get("candidate_id") or ""),
        )

    def select(self, candidate_set, *, component_version):
        if not self.verify_candidate_set(candidate_set):
            raise SafeCandidateSelectorError("candidate_set_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise SafeCandidateSelectorError("component_version_required")

        accepted = list(candidate_set["accepted_candidates"])
        selected = min(accepted, key=self._risk)
        risk_key = self._risk(selected)

        decision = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_selected_safe_candidate",
            "source_candidate_set_fingerprint": candidate_set[
                "validated_candidate_set_fingerprint"
            ],
            "source_request_fingerprint": candidate_set["source_request_fingerprint"],
            "snapshot_fingerprint": candidate_set["snapshot_fingerprint"],
            "selected_candidate_id": selected["candidate_id"],
            "selected_candidate_fingerprint": selected["candidate_fingerprint"],
            "title": selected.get("title"),
            "intent": selected.get("intent"),
            "files": list(selected["files"]),
            "tests": list(selected["tests"]),
            "rollback": selected["rollback"],
            "rules_applied": list(selected.get("rules_applied") or []),
            "selection_score": {
                "risk_score": risk_key[0],
                "file_count": risk_key[1],
                "test_count": risk_key[2],
                "description_size": risk_key[3],
            },
            "selection_reason": (
                "lowest deterministic bounded-risk score among fingerprint-valid "
                "accepted candidates"
            ),
            "selection_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        decision["selected_safe_candidate_fingerprint"] = _fingerprint(decision)
        return decision

    @staticmethod
    def verify(decision):
        value = dict(decision or {})
        fp = str(value.get("selected_safe_candidate_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("selected_safe_candidate_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_selected_safe_candidate":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("selection_only") is not True:
            return False
        if not value.get("selected_candidate_id"):
            return False
        if len(str(value.get("selected_candidate_fingerprint") or "")) != 64:
            return False
        if not value.get("files") or not value.get("tests") or not value.get("rollback"):
            return False

        score = dict(value.get("selection_score") or {})
        if int(score.get("risk_score") or -1) < 0:
            return False
        if int(score.get("file_count") or 0) != len(value.get("files") or []):
            return False
        if int(score.get("test_count") or 0) != len(value.get("tests") or []):
            return False

        return all(
            value.get(key) is False
            for key in (
                "execution_authorized",
                "repository_mutation_authorized",
                "network_authorized",
                "project_command_authorized",
                "push_authorized",
                "merge_authorized",
                "release_authorized",
                "promotion_authorized",
            )
        )
