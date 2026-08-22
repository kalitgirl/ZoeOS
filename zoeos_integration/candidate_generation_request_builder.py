from __future__ import annotations
import hashlib
import json

class CandidateGenerationRequestError(ValueError):
    pass

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _fingerprint(value):
    return hashlib.sha256(_canonical(value)).hexdigest()

class CandidateGenerationRequestBuilder:
    """Convert verified candidate-generation readiness into a bounded declarative request."""

    @staticmethod
    def verify_readiness(decision):
        value = dict(decision or {})
        fp = str(value.get("candidate_generation_readiness_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("candidate_generation_readiness_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_candidate_generation_readiness":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("binding_only") is not True:
            return False
        if value.get("ready_for_candidate_generation") is not True:
            return False
        if value.get("blockers"):
            return False
        if value.get("required_next_action") != "generate_bounded_candidates":
            return False
        if not value.get("changed_files") or not value.get("tests") or not value.get("rollback"):
            return False
        if len(str(value.get("snapshot_fingerprint") or "")) != 64:
            return False
        if len(str(value.get("preparation_packet_fingerprint") or "")) != 64:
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

    def build(self, readiness, *, component_version, max_candidates=3):
        if not self.verify_readiness(readiness):
            raise CandidateGenerationRequestError("candidate_generation_readiness_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise CandidateGenerationRequestError("component_version_required")

        try:
            max_candidates = int(max_candidates)
        except (TypeError, ValueError):
            raise CandidateGenerationRequestError("max_candidates_invalid")
        if max_candidates < 1 or max_candidates > 5:
            raise CandidateGenerationRequestError("max_candidates_out_of_range")

        changed_files = sorted({str(x).strip() for x in readiness["changed_files"] if str(x).strip()})
        tests = sorted({str(x).strip() for x in readiness["tests"] if str(x).strip()})
        rules = sorted({str(x).strip() for x in readiness.get("required_rules", []) if str(x).strip()})

        request = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_candidate_generation_request",
            "source_readiness_fingerprint": readiness["candidate_generation_readiness_fingerprint"],
            "snapshot_fingerprint": readiness["snapshot_fingerprint"],
            "preparation_packet_fingerprint": readiness["preparation_packet_fingerprint"],
            "repository_full_name": readiness.get("repository_full_name"),
            "branch": readiness.get("branch"),
            "head_sha": readiness.get("head_sha"),
            "max_candidates": max_candidates,
            "candidate_constraints": {
                "allowed_files": changed_files,
                "required_tests": tests,
                "rollback": readiness["rollback"],
                "required_rules": rules,
                "priority_blocker": readiness.get("priority_blocker"),
                "must_be_reversible": True,
                "must_be_offline": True,
                "must_not_be_destructive": True,
                "must_not_require_promotion": True,
                "must_not_execute_project_commands": True,
            },
            "generation_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        request["candidate_generation_request_fingerprint"] = _fingerprint(request)
        return request

    @staticmethod
    def verify(request):
        value = dict(request or {})
        fp = str(value.get("candidate_generation_request_fingerprint") or "")
        unsigned = dict(value)
        unsigned.pop("candidate_generation_request_fingerprint", None)

        if value.get("schema_version") != 1:
            return False
        if value.get("record_kind") != "zoeos_candidate_generation_request":
            return False
        if len(fp) != 64 or _fingerprint(unsigned) != fp:
            return False
        if value.get("generation_only") is not True:
            return False
        if not 1 <= int(value.get("max_candidates") or 0) <= 5:
            return False

        constraints = dict(value.get("candidate_constraints") or {})
        if not constraints.get("allowed_files"):
            return False
        if not constraints.get("required_tests"):
            return False
        if not constraints.get("rollback"):
            return False
        for key in (
            "must_be_reversible",
            "must_be_offline",
            "must_not_be_destructive",
            "must_not_require_promotion",
            "must_not_execute_project_commands",
        ):
            if constraints.get(key) is not True:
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
