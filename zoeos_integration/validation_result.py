from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib
import json

SCHEMA_VERSION = 1
ALLOWED_STATUSES = frozenset({"passed", "failed"})

class ValidationResultError(ValueError):
    pass

@dataclass(frozen=True)
class ValidationResultVerification:
    ok: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self):
        return asdict(self)

def _canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

def _sha256(value):
    return hashlib.sha256(value).hexdigest()

class SealedValidationResult:
    """
    Seal the factual outcome of running the registered test IDs declared in a
    v0.32 trusted-staging request.

    This object does not run tests. A separate trusted runner supplies results.
    The record cannot claim validation success unless every declared test has
    exactly one result and every one passed.
    """

    @staticmethod
    def _verify_request_shape(request):
        request = dict(request or {})
        reasons = []

        request_fp = request.get("request_fingerprint")
        material = dict(request)
        material.pop("request_fingerprint", None)

        if request.get("schema_version") != 1:
            reasons.append("request_schema_version")
        if not isinstance(request_fp, str) or len(request_fp) != 64:
            reasons.append("request_fingerprint_missing")
        elif _sha256(_canonical(material)) != request_fp:
            reasons.append("request_fingerprint_mismatch")

        for key in (
            "execution_authority",
            "push_authority",
            "merge_authority",
            "promotion_authority",
        ):
            if request.get(key) is not False:
                reasons.append("request_" + key + "_must_be_false")

        if not request.get("required_test_ids"):
            reasons.append("request_required_tests_missing")

        return tuple(reasons)

    def build(self, request, test_results, *, runner_id):
        request = dict(request or {})
        reasons = list(self._verify_request_shape(request))

        required = tuple(sorted(dict.fromkeys(
            str(x) for x in (request.get("required_test_ids") or [])
        )))
        supplied = list(test_results or [])

        if not runner_id or not str(runner_id).strip():
            reasons.append("runner_id_required")

        by_id = {}
        for raw in supplied:
            item = dict(raw or {})
            test_id = str(item.get("test_id") or "")
            status = str(item.get("status") or "")
            if not test_id:
                reasons.append("test_id_required")
                continue
            if test_id in by_id:
                reasons.append("duplicate_test_result:" + test_id)
                continue
            if test_id not in required:
                reasons.append("undeclared_test_result:" + test_id)
            if status not in ALLOWED_STATUSES:
                reasons.append("invalid_test_status:" + test_id)
            duration_ms = item.get("duration_ms")
            if duration_ms is not None:
                if not isinstance(duration_ms, int) or duration_ms < 0:
                    reasons.append("invalid_duration_ms:" + test_id)
            by_id[test_id] = {
                "test_id": test_id,
                "status": status,
                "duration_ms": duration_ms,
            }

        for test_id in required:
            if test_id not in by_id:
                reasons.append("missing_test_result:" + test_id)

        reasons = tuple(dict.fromkeys(reasons))
        if reasons:
            raise ValidationResultError("|".join(reasons))

        normalized = [by_id[test_id] for test_id in required]
        all_passed = all(item["status"] == "passed" for item in normalized)

        result = {
            "schema_version": SCHEMA_VERSION,
            "component_version": "0.33.0",
            "request_fingerprint": request["request_fingerprint"],
            "baseline_commit": request.get("baseline_commit"),
            "target_branch": request.get("target_branch"),
            "runner_id": str(runner_id).strip(),
            "required_test_ids": list(required),
            "test_results": normalized,
            "validation_status": "passed" if all_passed else "failed",
            "all_required_tests_reported": True,
            "claims_staged": False,
            "claims_pushed": False,
            "claims_merged": False,
            "claims_promoted": False,
            "merge_authority": False,
            "promotion_authority": False,
        }
        result["result_fingerprint"] = _sha256(_canonical(result))
        return result

    @staticmethod
    def verify(result):
        result = dict(result or {})
        reasons = []

        expected = result.get("result_fingerprint")
        material = dict(result)
        material.pop("result_fingerprint", None)

        if result.get("schema_version") != SCHEMA_VERSION:
            reasons.append("schema_version")
        if not isinstance(expected, str) or len(expected) != 64:
            reasons.append("result_fingerprint_missing")
        elif _sha256(_canonical(material)) != expected:
            reasons.append("result_fingerprint_mismatch")

        required = tuple(result.get("required_test_ids") or [])
        test_results = list(result.get("test_results") or [])
        ids = [str(x.get("test_id") or "") for x in test_results]

        if len(ids) != len(set(ids)):
            reasons.append("duplicate_test_ids")
        if tuple(ids) != tuple(required):
            reasons.append("test_result_set_mismatch")

        statuses = [str(x.get("status") or "") for x in test_results]
        if any(status not in ALLOWED_STATUSES for status in statuses):
            reasons.append("invalid_test_status")

        expected_status = (
            "passed"
            if required and len(statuses) == len(required) and all(x == "passed" for x in statuses)
            else "failed"
        )
        if result.get("validation_status") != expected_status:
            reasons.append("validation_status_false_claim")

        if result.get("all_required_tests_reported") is not True:
            reasons.append("all_required_tests_reported_must_be_true")

        for key in (
            "claims_staged",
            "claims_pushed",
            "claims_merged",
            "claims_promoted",
            "merge_authority",
            "promotion_authority",
        ):
            if result.get(key) is not False:
                reasons.append(key + "_must_be_false")

        return ValidationResultVerification(not reasons, tuple(reasons))

    @staticmethod
    def write(result, path):
        verification = SealedValidationResult.verify(result)
        if not verification.ok:
            raise ValidationResultError(
                "invalid_validation_result:" + ",".join(verification.reasons)
            )
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(
            json.dumps(result, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        temp.replace(path)
        return path

    @staticmethod
    def learning_event(result):
        """
        Privacy-minimised advisory event for the development ledger.
        Test IDs and outcome classes only; no logs or project contents.
        """
        verification = SealedValidationResult.verify(result)
        if not verification.ok:
            raise ValidationResultError("unverified_result_for_learning")
        failed = [
            item["test_id"]
            for item in result["test_results"]
            if item["status"] == "failed"
        ]
        return {
            "event_type": "trusted_validation_result",
            "outcome": result["validation_status"],
            "failed_checks": failed,
            "request_fingerprint": result["request_fingerprint"],
            "result_fingerprint": result["result_fingerprint"],
            "advisory_only": True,
        }
