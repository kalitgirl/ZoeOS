"""CI learning behavior across real journal writes, restarts and proposal ranking."""
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
import copy
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from skills.evolution import ci_learning as ci
from skills.evolution.evidence import evolution_snapshot
from skills.evolution.evolution_journal import EvolutionJournal, EvolutionJournalError
from skills.evolution.runtime_store import read_json
from skills.evolution.safe_evolution_proposal_engine import SafeEvolutionProposalEngine, VERSION
from skills.evolution.service import EvolutionRunner
from test_evolution import candidate

ROOT = Path(__file__).resolve().parents[1]
REPO = "kalitgirl/ZoeOS"
BASE, HEAD = "a" * 40, "b" * 40


def api_run(*, conclusion="success", run_id=501, attempt=1, head=HEAD, base=BASE):
    return {"id": run_id, "run_attempt": attempt, "run_number": 70, "repository": {"full_name": REPO},
            "head_repository": {"full_name": REPO}, "path": ci.WORKFLOW_PATH, "name": ci.WORKFLOW_NAME,
            "head_sha": head, "event": "pull_request", "status": "completed", "conclusion": conclusion,
            "pull_requests": [{"head": {"sha": head, "repo": {"url": "https://api.github.com/repos/" + REPO}},
                               "base": {"sha": base, "repo": {"url": "https://api.github.com/repos/" + REPO}}}]}


class FixtureGitHub:
    def __init__(self, runs, prior=None):
        self.values = runs
        self.prior = prior or {}
        self.calls = []

    def runs(self, repository, head):
        self.calls.append((repository, head))
        return {"workflow_runs": copy.deepcopy(self.values), "total_count": len(self.values)}

    def attempt(self, repository, run_id, attempt):
        self.calls.append((repository, run_id, attempt))
        return copy.deepcopy(self.prior[(run_id, attempt)])


class CILearningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copytree(ROOT / "skills/evolution", self.root / "skills/evolution", ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "ZOEOS_SYSTEM_MANIFEST.json").write_text('{"version":"fixture"}')
        self.candidates = [candidate(), candidate("candidate_b", .69)]
        (self.root / "skills/evolution/candidates.json").write_text(json.dumps(self.candidates))
        self.runner = EvolutionRunner(self.root)
        self.proposal = self.runner.execute()["proposal"]
        self.client = FixtureGitHub([api_run()])
        self.sync = ci.CILearningSync(self.root, client=self.client)
        self.runner.ci_sync = self.sync

    def register(self, **kwargs):
        values = {"repository": REPO, "baseline_commit_sha": BASE, "candidate_head_sha": HEAD, "autonomy_decision": "allow"}
        values.update(kwargs)
        return ci.register_change(self.root, self.proposal, **values)

    def test_unconfigured_sync_has_no_network_or_writes(self):
        self.assertEqual(self.sync.sync_once()["state"], "not_configured")
        self.assertEqual(self.client.calls, [])
        self.assertFalse((self.root / ".zoeos_runtime").exists())

    def test_registration_is_idempotent_and_retains_exact_proposal_binding(self):
        target = self.register()
        original = self.sync.path.read_bytes()
        self.assertEqual(target, self.register())
        self.assertEqual(original, self.sync.path.read_bytes())
        self.assertEqual(target["proposal_fingerprint"], self.proposal["evolution_proposal_fingerprint"])
        with self.assertRaisesRegex(ValueError, "tracking_revision_conflict"):
            self.register(baseline_commit_sha="c" * 40)
        with self.assertRaisesRegex(ValueError, "tracking_repository_conflict"):
            self.register(repository="another/Repo")

    def test_registration_rejects_tampered_proposal_and_invalid_bindings(self):
        self.proposal["selected_candidate"]["confidence"] = 1
        with self.assertRaisesRegex(ValueError, "tracking_proposal_invalid"):
            self.register()
        self.proposal = self.runner.execute()["proposal"]
        for values in ({"candidate_head_sha": "branch"}, {"repository": "../ZoeOS"}, {"autonomy_decision": True}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.register(**values)
        self.assertFalse(self.sync.path.exists())

    def test_success_changes_ranking_and_persists_through_restart_without_double_counting(self):
        self.register()
        before = self.runner.execute()["proposal"]["selected_candidate"]["score"]
        self.assertEqual(self.sync.sync_once()["imported"], 1)
        journal_bytes = self.sync.journal.path.read_bytes()
        result = self.runner.execute()
        self.assertEqual(result["proposal"]["selected_candidate"]["score"], round(before + .04, 6))
        self.assertEqual(result["evidence"]["ci"]["records_used"], 1)
        self.assertTrue(SafeEvolutionProposalEngine.verify(result["proposal"]).ok)
        recreated = ci.CILearningSync(self.root, client=self.client)
        self.assertEqual(recreated.sync_once()["imported"], 0)
        self.assertEqual(journal_bytes, self.sync.journal.path.read_bytes())
        self.assertEqual(result["proposal"], EvolutionRunner(self.root).execute()["proposal"])
        self.assertIn("1 CI outcomes", self.runner.execute({"action": "status"})["message"])

    def test_failure_changes_winner_and_timeout_is_failure(self):
        self.register()
        self.client.values = [api_run(conclusion="failure"), api_run(conclusion="timed_out", run_id=502)]
        self.assertEqual(self.sync.sync_once()["imported"], 2)
        proposal = self.runner.execute()["proposal"]
        self.assertEqual(proposal["selected_candidate"]["candidate_id"], "candidate_b")
        learned = next(row for row in proposal["ranked_candidates"] if row["candidate_id"] == "candidate_a")
        self.assertEqual(learned["learning_adjustment"], -.12)
        self.assertEqual(learned["learning"]["failures"], 2)
        outcomes, _ = evolution_snapshot(self.sync.journal.path)
        self.assertIn("github_validation_timed_out", outcomes[1]["failure_reasons"])

    def test_rerun_retains_failed_prior_attempt_and_new_success(self):
        self.register()
        self.client.values = [api_run(attempt=2)]
        self.client.prior[(501, 1)] = api_run(conclusion="failure")
        self.assertEqual(self.sync.sync_once()["imported"], 2)
        values, _ = evolution_snapshot(self.sync.journal.path)
        self.assertEqual([row["outcome"] for row in values], ["failure", "success"])
        self.assertEqual(len({row["attempt_id"] for row in values}), 2)
        self.assertEqual(self.sync.sync_once()["imported"], 0)

    def test_cancelled_skipped_neutral_and_unfinished_do_not_lower_confidence(self):
        self.register()
        self.client.values = [api_run(conclusion=value, run_id=510+i) for i, value in enumerate(
            ("cancelled", "skipped", "neutral", "action_required", "stale"))]
        self.client.values += [api_run(run_id=520) | {"status": "in_progress", "conclusion": None}]
        result = self.sync.sync_once()
        self.assertEqual(result["imported"], 0)
        self.assertEqual(result["ignored"], 6)
        self.assertFalse(self.sync.journal.path.exists())
        self.assertEqual(self.runner.execute()["proposal"], self.proposal)

    def test_unauthorized_development_is_not_promoted_by_green_ci(self):
        self.register(autonomy_decision="reject")
        self.assertEqual(self.sync.sync_once()["imported"], 1)
        values, _ = evolution_snapshot(self.sync.journal.path)
        self.assertEqual(values[0]["validation_status"], "success")
        self.assertEqual(values[0]["outcome"], "failure")
        self.assertEqual(values[0]["autonomy_decision"], "reject")
        self.assertEqual(values[0]["failure_reasons"], ["development_authorization_rejected"])

    def test_wrong_repository_revision_workflow_base_and_types_cannot_create_learning(self):
        self.register()
        changes = [
            {"repository": {"full_name": "another/Repo"}}, {"head_repository": {"full_name": "fork/ZoeOS"}},
            {"head_sha": "c"*40}, {"name": "different"},
            {"pull_requests": []}, {"pull_requests": api_run(base="c"*40)["pull_requests"]},
            {"event": "pull_request_target"}, {"run_attempt": True}, {"id": True},
            {"run_number": "70"}, {"conclusion": "invented"}, {"status": "queued"},
        ]
        for change in changes:
            with self.subTest(change=change):
                self.client.values = [api_run() | change]
                result = self.sync.sync_once()
                self.assertEqual(result["state"], "error", result)
                self.assertFalse(self.sync.journal.path.exists())

    def test_unrelated_workflow_results_do_not_become_development_outcomes(self):
        self.register()
        self.client.values = [api_run(), api_run(run_id=502, conclusion="failure") | {"path": ".github/workflows/another.yml"}]
        result = self.sync.sync_once()
        self.assertEqual(result["imported"], 1)
        self.assertEqual(result["ignored"], 1)
        self.assertEqual(self.sync.journal.status()["failure_count"], 0)

    def test_invalid_batch_and_conflicting_completed_attempt_do_not_overwrite_history(self):
        self.register()
        self.client.values = [api_run(), api_run(run_id=502) | {"head_sha": "c"*40}]
        self.assertEqual(self.sync.sync_once()["state"], "error")
        self.assertFalse(self.sync.journal.path.exists())
        self.client.values = [api_run()]
        self.sync.sync_once()
        original = self.sync.journal.path.read_bytes()
        self.client.values = [api_run(run_id=502), api_run(conclusion="failure")]
        result = self.sync.sync_once()
        self.assertEqual(result["error"], "conflicting_ci_attempt")
        self.assertEqual(original, self.sync.journal.path.read_bytes())

    def test_duplicate_api_rows_and_concurrent_synchronizers_count_once(self):
        self.register()
        self.client.values = [api_run(), api_run()]
        syncs = [ci.CILearningSync(self.root, client=self.client) for _ in range(8)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda sync: sync.sync_once(), syncs))
        self.assertTrue(all(result["state"] == "ready" for result in results), results)
        self.assertEqual(sum(result["imported"] for result in results), 1)
        self.assertEqual(self.sync.journal.status()["record_count"], 1)
        self.assertEqual(len(evolution_snapshot(self.sync.journal.path)[0]), 1)

    def test_api_bounds_and_missing_rerun_identity_block_learning(self):
        self.register()
        for response in ({"workflow_runs": [], "total_count": 101}, {"workflow_runs": [], "total_count": 1},
                         {"workflow_runs": [], "total_count": True}):
            with patch.object(self.client, "runs", return_value=response):
                self.assertEqual(self.sync.sync_once()["state"], "error")
        self.client.values = [api_run(attempt=ci.MAX_ATTEMPTS + 1)]
        self.assertEqual(self.sync.sync_once()["state"], "error")
        self.client.values = [api_run(attempt=2)]
        self.client.prior[(501, 1)] = api_run(run_id=999)
        self.assertEqual(self.sync.sync_once()["error"], "ci_run_id_mismatch")
        self.assertFalse(self.sync.journal.path.exists())

    def test_sync_request_budget_exhaustion_retains_existing_history(self):
        self.register()
        self.client.values = [api_run(attempt=2)]
        self.client.prior[(501, 1)] = api_run(conclusion="failure")
        with patch.object(ci, "MAX_SYNC_REQUESTS", 1):
            self.assertEqual(self.sync.sync_once()["error"], "ci_sync_request_budget_exceeded")
        self.assertFalse(self.sync.journal.path.exists())

    def test_corrupt_history_prevents_network_and_status_reports_stale_history(self):
        self.register()
        self.sync.sync_once()
        self.client.calls.clear()
        self.sync.journal.path.write_text('{"schema_version":1,"schema_version":1}')
        self.assertEqual(self.sync.sync_once()["state"], "error")
        self.assertEqual(self.client.calls, [])
        with self.assertRaisesRegex(ValueError, "history"):
            self.runner.execute()

    def test_fetch_failure_keeps_previous_verified_history_and_reports_error(self):
        self.register()
        self.sync.sync_once()
        original = self.sync.journal.path.read_bytes()
        with patch.object(self.client, "runs", side_effect=ci.CILearningError("github_http_403")):
            self.assertEqual(self.sync.sync_once()["state"], "error")
        self.assertEqual(original, self.sync.journal.path.read_bytes())
        status = self.runner.execute({"action": "status"})
        self.assertIn("last sync failed", status["message"])
        self.assertEqual(status["evidence"]["ci"]["records_used"], 1)
        self.assertIn("last CI sync failed", self.runner.execute()["message"])

    def test_legacy_journal_metadata_is_preserved_without_inventing_ci_provenance(self):
        self.sync.journal.append(candidate_id="candidate_a", proposal_fingerprint="d"*64, outcome="success",
                                 validation_passed=True, rollback_performed=False, starting_confidence=.6,
                                 evidence={"validation": "legacy-host"})
        result = self.runner.execute()
        self.assertEqual(result["evidence"]["ci"]["metadata_only_records"], 1)
        self.assertEqual(result["evidence"]["ci"]["candidate_confidence"]["candidate_a"], .65)
        self.assertEqual(result["proposal"]["selected_candidate"]["learning_adjustment"], 0)

    def test_rehashed_ci_semantic_mismatch_cannot_be_used(self):
        target = self.register()
        record = ci._admit_run(api_run(), REPO, target, expected_id=501, expected_attempt=1)
        record["evidence"]["conclusion"] = "failure"
        self.sync.journal.append(**record)
        self.assertTrue(self.sync.journal.status()["verification"]["ok"])
        with self.assertRaisesRegex(ValueError, "ci_journal_result_mismatch"):
            self.runner.execute()

    def test_background_worker_runs_and_closes_without_entering_chat_execution(self):
        self.register()
        completed = Event()
        original = self.sync.sync_once
        def run():
            try:
                return original()
            finally:
                completed.set()
        with patch.object(self.sync, "sync_once", side_effect=run):
            self.sync.start()
            self.assertTrue(completed.wait(5))
            self.sync.close()
        self.assertFalse(self.sync._thread.is_alive())
        self.assertEqual(self.sync.journal.status()["record_count"], 1)
        with patch.object(self.client, "runs", side_effect=AssertionError("chat must not fetch")):
            self.runner.execute()
            with self.assertRaises(ValueError):
                self.runner.execute({"action": "journal_append", "evidence": {}})


class RuntimeJournalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "journal.json"

    def append(self, identifier):
        return EvolutionJournal(self.path).append(candidate_id="candidate_a", proposal_fingerprint=f"{identifier:064x}",
            outcome="success", validation_passed=True, rollback_performed=False, starting_confidence=.5)

    def test_separate_writers_keep_every_record_and_confidence_chain(self):
        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(self.append, range(24)))
        payload = EvolutionJournal(self.path).read_verified()
        self.assertEqual(len(payload["records"]), 24)
        self.assertEqual([row["sequence"] for row in payload["records"]], list(range(1, 25)))
        self.assertEqual(payload["records"][-1]["confidence_after"], 1)

    def test_full_journal_accepts_identical_replay_but_not_new_learning(self):
        with patch.object(EvolutionJournal, "MAX_RECORDS", 2):
            self.append(1)
            self.append(2)
            original = self.path.read_bytes()
            self.assertEqual(self.append(1)["sequence"], 1)
            self.assertEqual(original, self.path.read_bytes())
            with self.assertRaisesRegex(EvolutionJournalError, "capacity"):
                self.append(3)

    def test_invalid_json_nonfinite_and_size_limit_fail_closed(self):
        for raw in ('{"records":[],"records":[]}', '{"value":NaN}', '{"value":1e999}', '[]'):
            self.path.write_text(raw)
            self.assertFalse(EvolutionJournal(self.path).status()["verification"]["ok"])
            with self.assertRaises(ValueError):
                self.append(1)
        self.path.write_bytes(b" " * (EvolutionJournal.MAX_JOURNAL_BYTES + 1))
        with self.assertRaises(ValueError):
            EvolutionJournal(self.path).read_verified()

    def test_symlink_parents_dangling_symlink_and_fifo_are_rejected(self):
        target = self.root / "missing"
        self.path.symlink_to(target)
        with self.assertRaises(ValueError):
            self.append(1)
        self.assertFalse(target.exists())
        self.path.unlink()
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            read_json(self.path, 10)
        self.path.unlink()
        real = self.root / "real"
        real.mkdir()
        link = self.root / "linked"
        link.symlink_to(real, target_is_directory=True)
        with self.assertRaises(ValueError):
            read_json(link / "file.json", 10)


class GitHubTransportTests(unittest.TestCase):
    def test_fixed_origin_get_and_bounded_response(self):
        client = ci.GitHubCIClient(token="fixture-private-value")
        with patch.object(client._opener, "open", return_value=io.BytesIO(b'{"total_count":0,"workflow_runs":[]}')) as get:
            client.runs(REPO, HEAD)
            request = get.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertTrue(request.full_url.startswith("https://api.github.com/repos/kalitgirl/ZoeOS/actions/runs?"))
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture-private-value")
            self.assertEqual(get.call_args.kwargs["timeout"], 10)
        for raw in (b'{}' * ci.MAX_RESPONSE, b'{"x":1,"x":2}', b'[]'):
            with patch.object(client._opener, "open", return_value=io.BytesIO(raw)), self.assertRaises(ValueError):
                client.runs(REPO, HEAD)

    def test_errors_do_not_disclose_body_or_credentials_and_redirects_are_blocked(self):
        client = ci.GitHubCIClient(token="fixture-private-value")
        error = HTTPError("https://api.github.com", 403, "fixture-private-value", {}, io.BytesIO(b"fixture-private-value"))
        with patch.object(client._opener, "open", side_effect=error), self.assertRaisesRegex(ci.CILearningError, "^github_http_403$"):
            client.runs(REPO, HEAD)
        with self.assertRaisesRegex(ci.CILearningError, "redirect"):
            ci._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.invalid")
        with self.assertRaises(ValueError):
            client.runs("../anything", HEAD)
        with patch.object(client._opener, "open", side_effect=IncompleteRead(b"credential-must-not-leak", 20)), self.assertRaisesRegex(
            ci.CILearningError, "^github_response_unavailable_or_invalid$"
        ):
            client.runs(REPO, HEAD)


if __name__ == "__main__":
    unittest.main()
