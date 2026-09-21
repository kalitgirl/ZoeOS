"""Host-owned, read-only GitHub validation sync into the existing Evolution Journal.

Tracking is registered by a trusted development host after it retains a proposal
and the exact baseline/candidate commits. Chat has no registration or sync action.
GitHub metadata reports CI outcomes, not merge, deployment or execution approval.
"""
from __future__ import annotations

from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
import re
from threading import Event, Lock, Thread
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from zoeos_integration.verified_outcome_learning import make_outcome_evidence
from .evolution_journal import EvolutionJournal
from .runtime_store import atomic_write, decode, read_json, write_lock
from .safe_evolution_proposal_engine import SafeEvolutionProposalEngine, canonical, fingerprint

TRACKING_SCHEMA = "zoeos.evolution-ci-tracking.v1"
TRACKING_PATH = Path(".zoeos_runtime/evolution/ci-tracked-changes.json")
JOURNAL_PATH = Path(".zoeos_runtime/evolution/evolution-journal.json")
WORKFLOW_PATH = ".github/workflows/zoeos-v081-avatar.yml"
WORKFLOW_NAME = "ZoeOS runtime validation"
MAX_TRACKED = 32
MAX_RUNS = 100
MAX_ATTEMPTS = 10
MAX_RESPONSE = 2 * 1024 * 1024
MAX_SYNC_REQUESTS = 64
MAX_SYNC_SECONDS = 60
REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$")
SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA64 = re.compile(r"^[0-9a-f]{64}$")
TARGET_KEYS = {"candidate_id", "proposal_fingerprint", "starting_confidence", "baseline_commit_sha",
               "candidate_head_sha", "autonomy_decision"}
EVIDENCE_KEYS = {"source", "repository", "workflow_path", "run_id", "run_attempt", "run_number", "event",
                 "baseline_commit_sha", "candidate_head_sha", "conclusion", "autonomy_decision",
                 "starting_confidence", "tracking_fingerprint"}


class CILearningError(ValueError):
    pass


def _require(condition, reason):
    if not condition:
        raise CILearningError(reason)


def _positive(value):
    return type(value) is int and value > 0


def _target(value):
    _require(isinstance(value, dict) and set(value) == TARGET_KEYS, "tracking_target_shape")
    _require(isinstance(value["candidate_id"], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value["candidate_id"]), "tracking_candidate_id")
    for key, pattern in (("proposal_fingerprint", SHA64), ("baseline_commit_sha", SHA40), ("candidate_head_sha", SHA40)):
        _require(isinstance(value[key], str) and pattern.fullmatch(value[key]), "tracking_" + key)
    confidence = value["starting_confidence"]
    _require(type(confidence) in (int, float) and 0 <= confidence <= 1, "tracking_confidence")
    _require(value["autonomy_decision"] in ("allow", "reject"), "tracking_autonomy_decision")
    return dict(value)


def _config(value):
    _require(isinstance(value, dict) and set(value) == {"schema", "repository", "targets"}, "tracking_config_shape")
    _require(value["schema"] == TRACKING_SCHEMA, "tracking_schema")
    _require(isinstance(value["repository"], str) and REPOSITORY.fullmatch(value["repository"]), "tracking_repository")
    rows = value["targets"]
    _require(isinstance(rows, list) and len(rows) <= MAX_TRACKED, "tracking_target_limit")
    targets = [_target(row) for row in rows]
    _require(len({row["candidate_head_sha"] for row in targets}) == len(targets), "duplicate_tracked_revision")
    return {**value, "targets": targets}


def register_change(project_root, proposal, *, repository, baseline_commit_sha, candidate_head_sha, autonomy_decision):
    """Trusted host API: persist an immutable candidate-to-revision binding.

    The caller supplies the retained development authorization decision; neither
    a proposal hash nor a green CI run supplies that authorization.
    """
    _require(SafeEvolutionProposalEngine.verify(proposal).ok, "tracking_proposal_invalid")
    selected = proposal["selected_candidate"]
    target = _target({"candidate_id": selected["candidate_id"],
                      "proposal_fingerprint": proposal["evolution_proposal_fingerprint"],
                      "starting_confidence": selected["confidence"],
                      "baseline_commit_sha": baseline_commit_sha, "candidate_head_sha": candidate_head_sha,
                      "autonomy_decision": autonomy_decision})
    path = Path(project_root) / TRACKING_PATH
    initial = _config({"schema": TRACKING_SCHEMA, "repository": repository, "targets": [target]})
    with write_lock(path):
        current = read_json(path, 64 * 1024)
        if current is None:
            updated = initial
        else:
            current = _config(current)
            _require(current["repository"] == repository, "tracking_repository_conflict")
            matches = [row for row in current["targets"] if row["candidate_head_sha"] == candidate_head_sha]
            if matches:
                _require(matches[0] == target, "tracking_revision_conflict")
                return target
            updated = _config({**current, "targets": current["targets"] + [target]})
        atomic_write(path, canonical(updated) + b"\n")
    return target


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise CILearningError("github_redirect_rejected")


class GitHubCIClient:
    """Fixed GitHub API origin, bounded JSON, no writes or token-bearing errors."""
    def __init__(self, token=None):
        self._token = token
        self._opener = build_opener(_NoRedirect())

    def _get(self, repository, suffix):
        _require(isinstance(repository, str) and REPOSITORY.fullmatch(repository), "github_repository_invalid")
        url = "https://api.github.com/repos/" + repository + suffix
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "ZoeOS-Evolution-CI"}
        if self._token:
            headers["Authorization"] = "Bearer " + self._token
        try:
            with self._opener.open(Request(url, headers=headers, method="GET"), timeout=10) as response:
                raw = response.read(MAX_RESPONSE + 1)
            _require(len(raw) <= MAX_RESPONSE, "github_response_limit")
            result = decode(raw)
            _require(isinstance(result, dict), "github_response_shape")
            return result
        except HTTPError as exc:
            raise CILearningError("github_http_" + str(exc.code)) from None
        except (URLError, HTTPException, OSError, UnicodeError, ValueError, RecursionError) as exc:
            if isinstance(exc, CILearningError):
                raise
            raise CILearningError("github_response_unavailable_or_invalid") from None

    def runs(self, repository, head_sha):
        _require(isinstance(head_sha, str) and SHA40.fullmatch(head_sha), "github_head_invalid")
        return self._get(repository, "/actions/runs?" +
                         urlencode({"head_sha": head_sha, "per_page": MAX_RUNS}))

    def attempt(self, repository, run_id, attempt):
        _require(_positive(run_id) and _positive(attempt), "github_attempt_invalid")
        return self._get(repository, f"/actions/runs/{run_id}/attempts/{attempt}")


def _admit_run(run, repository, target, *, expected_id, expected_attempt):
    """Validate API identity before classifying a result. Unfinished runs are neutral."""
    _require(isinstance(run, dict), "ci_run_shape")
    _require(_positive(run.get("id")) and run["id"] == expected_id, "ci_run_id_mismatch")
    _require(_positive(run.get("run_attempt")) and run["run_attempt"] == expected_attempt, "ci_attempt_mismatch")
    _require(_positive(run.get("run_number")), "ci_run_number_invalid")
    _require(isinstance(run.get("repository"), dict) and run["repository"].get("full_name") == repository, "ci_repository_mismatch")
    _require(isinstance(run.get("head_repository"), dict) and run["head_repository"].get("full_name") == repository, "ci_head_repository_mismatch")
    _require(run.get("path") == WORKFLOW_PATH and run.get("name") == WORKFLOW_NAME, "ci_workflow_mismatch")
    _require(run.get("head_sha") == target["candidate_head_sha"], "ci_candidate_revision_mismatch")
    _require(run.get("event") in {"pull_request", "push"}, "ci_event_unsupported")
    if run["event"] == "pull_request":
        prs = run.get("pull_requests")
        _require(isinstance(prs, list) and len(prs) == 1 and isinstance(prs[0], dict), "ci_pull_request_binding_missing")
        pr = prs[0]
        for part, expected in (("head", target["candidate_head_sha"]), ("base", target["baseline_commit_sha"])):
            binding = pr.get(part)
            _require(isinstance(binding, dict) and binding.get("sha") == expected, "ci_pull_request_" + part + "_mismatch")
            _require(isinstance(binding.get("repo"), dict) and binding["repo"].get("url") == "https://api.github.com/repos/" + repository,
                     "ci_pull_request_repository_mismatch")
    status, conclusion = run.get("status"), run.get("conclusion")
    if status != "completed":
        _require(status in {"queued", "in_progress", "requested", "waiting", "pending"} and conclusion is None, "ci_run_state_invalid")
        return None
    if conclusion in {"cancelled", "skipped", "neutral", "action_required", "stale"}:
        return None
    _require(conclusion in {"success", "failure", "timed_out"}, "ci_conclusion_invalid")
    passed = conclusion == "success"
    return {
        "candidate_id": target["candidate_id"], "proposal_fingerprint": target["proposal_fingerprint"],
        "starting_confidence": target["starting_confidence"],
        "outcome": "success" if passed and target["autonomy_decision"] == "allow" else "failure",
        "validation_passed": passed, "rollback_performed": False,
        "evidence": {"source": "github_actions_v1", "repository": repository, "workflow_path": WORKFLOW_PATH,
                     "run_id": run["id"], "run_attempt": run["run_attempt"], "run_number": run["run_number"],
                     "event": run["event"], "conclusion": conclusion,
                     "baseline_commit_sha": target["baseline_commit_sha"], "candidate_head_sha": target["candidate_head_sha"],
                     "autonomy_decision": target["autonomy_decision"], "starting_confidence": target["starting_confidence"],
                     "tracking_fingerprint": fingerprint(target)},
    }


def record_outcome(record):
    """Normalize only CI-bound journal records into existing development evidence."""
    evidence = record["evidence"]
    if evidence.get("source") != "github_actions_v1":
        return None
    _require(set(evidence) == EVIDENCE_KEYS, "ci_journal_evidence_shape")
    target = _target({key: record[key] if key in {"candidate_id", "proposal_fingerprint"} else evidence[key] for key in TARGET_KEYS})
    _require(evidence["tracking_fingerprint"] == fingerprint(target), "ci_tracking_fingerprint_mismatch")
    _require(isinstance(evidence["repository"], str) and REPOSITORY.fullmatch(evidence["repository"]), "ci_journal_repository")
    _require(evidence["workflow_path"] == WORKFLOW_PATH and evidence["event"] in {"pull_request", "push"}, "ci_journal_workflow")
    _require(all(_positive(evidence[key]) for key in ("run_id", "run_attempt", "run_number")), "ci_journal_run_identity")
    _require(evidence["conclusion"] in {"success", "failure", "timed_out"}, "ci_journal_conclusion")
    passed = evidence["conclusion"] == "success"
    success = passed and target["autonomy_decision"] == "allow"
    _require(record["validation_passed"] is passed and record["rollback_performed"] is False and record["outcome"] == ("success" if success else "failure"), "ci_journal_result_mismatch")
    reasons = ([] if passed else ["github_validation_" + evidence["conclusion"]])
    if target["autonomy_decision"] == "reject":
        reasons.append("development_authorization_rejected")
    return make_outcome_evidence(
        attempt_id=f"github:{evidence['repository']}:{evidence['run_id']}:{evidence['run_attempt']}",
        candidate_key=record["candidate_id"], baseline_commit_sha=target["baseline_commit_sha"],
        resulting_commit_sha=target["candidate_head_sha"], outcome="success" if success else "failure",
        validation_status="success" if passed else "failure", autonomy_decision=target["autonomy_decision"],
        rollback_state="not_needed", failure_reasons=reasons,
    )


class CILearningSync:
    def __init__(self, project_root, *, token=None, client=None, interval_seconds=300):
        self.root = Path(project_root)
        self.path = self.root / TRACKING_PATH
        self.journal = EvolutionJournal(self.root / JOURNAL_PATH)
        self.client = client if client is not None else GitHubCIClient(token)
        self.interval = max(60, interval_seconds)
        self._stop = Event()
        self._lock = Lock()
        self._thread = None
        self._status = {"state": "not_configured", "imported": 0, "last_checked": None}

    def status(self):
        return dict(self._status)

    def sync_once(self):
        with self._lock:
            checked = datetime.now(timezone.utc).isoformat()
            imported = 0
            deadline = time.monotonic() + MAX_SYNC_SECONDS
            requests = 0
            def fetch(method, *args):
                nonlocal requests
                _require(not self._stop.is_set(), "ci_sync_stopped")
                _require(requests < MAX_SYNC_REQUESTS and time.monotonic() < deadline, "ci_sync_request_budget_exceeded")
                requests += 1
                return method(*args)
            try:
                config = read_json(self.path, 64 * 1024)
                if config is None:
                    self._status = {"state": "not_configured", "imported": 0, "last_checked": checked}
                    return self.status()
                config = _config(config)
                existing = self.journal.read_verified()["records"]
                for record in existing:
                    record_outcome(record)
                staged = []
                ignored = 0
                for target in config["targets"]:
                    response = fetch(self.client.runs, config["repository"], target["candidate_head_sha"])
                    _require(isinstance(response, dict), "ci_runs_response_shape")
                    rows = response.get("workflow_runs")
                    total = response.get("total_count")
                    _require(type(total) is int and 0 <= total <= MAX_RUNS and isinstance(rows, list) and len(rows) == total, "ci_runs_incomplete_or_over_limit")
                    for run in rows:
                        _require(isinstance(run, dict) and isinstance(run.get("path"), str), "ci_run_shape")
                        if run["path"] != WORKFLOW_PATH:
                            ignored += 1
                            continue
                        _require(isinstance(run, dict) and _positive(run.get("run_attempt")) and run["run_attempt"] <= MAX_ATTEMPTS and _positive(run.get("id")), "ci_attempt_limit_or_identity")
                        latest = run["run_attempt"]
                        # Replay every API attempt; a later success cannot erase an earlier failure.
                        for attempt in range(1, latest + 1):
                            value = run if attempt == latest else fetch(self.client.attempt, config["repository"], run["id"], attempt)
                            record = _admit_run(value, config["repository"], target, expected_id=run["id"], expected_attempt=attempt)
                            if record is None:
                                ignored += 1
                            else:
                                record_outcome(record)
                                staged.append(record)
                # Validate the entire fetched batch before touching persistent learning.
                identities = {}
                for record in staged:
                    evidence = record["evidence"]
                    key = (evidence["repository"], evidence["run_id"], evidence["run_attempt"])
                    _require(key not in identities or identities[key] == record, "conflicting_ci_attempt")
                    identities[key] = record
                # Detect conflicts with retained attempts before importing this batch.
                retained = {(row["evidence"].get("repository"), row["evidence"].get("run_id"), row["evidence"].get("run_attempt")): row
                            for row in existing if row["evidence"].get("source") == "github_actions_v1"}
                for key, record in identities.items():
                    if key in retained:
                        previous = retained[key]
                        _require(all(previous[field] == record[field] for field in
                                     ("candidate_id", "proposal_fingerprint", "outcome", "validation_passed", "rollback_performed", "evidence")),
                                 "conflicting_ci_attempt")
                for record in identities.values():
                    if self._stop.is_set():
                        break
                    written = self.journal.append_with_status(**record)
                    imported += int(written["appended"])
                self._status = {"state": "stopped" if self._stop.is_set() else "ready", "imported": imported,
                                "ignored": ignored, "tracked_changes": len(config["targets"]), "last_checked": checked}
            except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
                # No raw HTTP body, token, filesystem path or test output reaches ChatBox.
                reason = str(exc) if isinstance(exc, CILearningError) else "ci_sync_invalid_or_unavailable_evidence"
                self._status = {"state": "error", "error": reason, "imported": imported, "last_checked": checked}
            return self.status()

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        def work():
            while not self._stop.is_set():
                self.sync_once()
                self._stop.wait(self.interval)
        self._thread = Thread(target=work, name="zoe-evolution-ci", daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
