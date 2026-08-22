from __future__ import annotations
import hashlib
import json


class CandidateSetValidatorError(ValueError):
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


class CandidateSetValidator:
    """Validate declarative candidates against an exact generation request."""

    @staticmethod
    def verify_request(request):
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
        max_candidates = int(value.get("max_candidates") or 0)
        if not 1 <= max_candidates <= 5:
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

    def validate(self, request, candidates, *, component_version):
        if not self.verify_request(request):
            raise CandidateSetValidatorError("candidate_generation_request_not_verified")

        version = str(component_version or "").strip()
        if not version:
            raise CandidateSetValidatorError("component_version_required")

        rows = [dict(x or {}) for x in (candidates or [])]
        if not rows:
            raise CandidateSetValidatorError("candidates_required")
        if len(rows) > int(request["max_candidates"]):
            raise CandidateSetValidatorError("candidate_count_exceeds_request")

        constraints = dict(request["candidate_constraints"])
        allowed_files = set(constraints["allowed_files"])
        required_tests = set(constraints["required_tests"])
        required_rollback = str(constraints["rollback"]).strip()
        required_rules = set(constraints.get("required_rules") or [])

        accepted = []
        rejected = []
        seen_ids = set()

        for index, row in enumerate(rows):
            candidate_id = str(
                row.get("candidate_id") or f"candidate-{index + 1}"
            ).strip()
            reasons = []

            if candidate_id in seen_ids:
                reasons.append("duplicate_candidate_id")
            seen_ids.add(candidate_id)

            files = sorted({
                str(x).strip()
                for x in row.get("files", [])
                if str(x).strip()
            })
            tests = sorted({
                str(x).strip()
                for x in row.get("tests", [])
                if str(x).strip()
            })
            rules = set(
                str(x).strip()
                for x in row.get("rules_applied", [])
                if str(x).strip()
            )
            rollback = str(row.get("rollback") or "").strip()

            if not files:
                reasons.append("files_required")
            if any(path not in allowed_files for path in files):
                reasons.append("file_scope_outside_request")
            if set(tests) != required_tests:
                reasons.append("required_tests_mismatch")
            if rollback != required_rollback:
                reasons.append("rollback_mismatch")
            if required_rules and not required_rules.issubset(rules):
                reasons.append("required_rules_missing")

            if row.get("requires_network") is True:
                reasons.append("network_dependency_forbidden")
            if row.get("destructive") is True:
                reasons.append("destructive_change_forbidden")
            if row.get("requires_promotion") is True:
                reasons.append("promotion_required_forbidden")
            if row.get("executes_project_commands") is True:
                reasons.append("project_command_execution_forbidden")
            if row.get("reversible") is not True:
                reasons.append("reversible_required")

            normalized = {
                "candidate_id": candidate_id,
                "title": str(row.get("title") or "").strip(),
                "intent": str(row.get("intent") or "").strip(),
                "files": files,
                "tests": tests,
                "rollback": rollback,
                "rules_applied": sorted(rules),
                "reversible": row.get("reversible") is True,
                "accepted": not reasons,
                "rejection_reasons": reasons,
            }
            normalized["candidate_fingerprint"] = _fingerprint(normalized)
            (accepted if not reasons else rejected).append(normalized)

        if not accepted:
            raise CandidateSetValidatorError("no_candidate_satisfies_request")

        result = {
            "schema_version": 1,
            "component_version": version,
            "record_kind": "zoeos_validated_candidate_set",
            "source_request_fingerprint": request[
                "candidate_generation_request_fingerprint"
            ],
            "snapshot_fingerprint": request["snapshot_fingerprint"],
            "accepted_candidates": sorted(
                accepted, key=lambda x: x["candidate_id"]
            ),
            "rejected_candidates": sorted(
                rejected, key=lambda x: x["candidate_id"]
            ),
            "accepted_count": len(accepted),
            "rejected_count": len(rejected),
            "selection_ready": True,
            "validation_only": True,
            "execution_authorized": False,
            "repository_mutation_authorized": False,
            "network_authorized": False,
            "project_command_authorized": False,
            "push_authorized": False,
            "merge_authorized": False,
            "release_authorized": False,
            "promotion_authorized": False,
        }
        result["validated_candidate_set_fingerprint"] = _fingerprint(result)
        return result

    @staticmethod
    def verify(result):
        value = dict(result or {})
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

        for candidate in accepted:
            if candidate.get("accepted") is not True:
                return False
            if candidate.get("rejection_reasons"):
                return False
            cfp = str(candidate.get("candidate_fingerprint") or "")
            material = dict(candidate)
            material.pop("candidate_fingerprint", None)
            if len(cfp) != 64 or _fingerprint(material) != cfp:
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
