"""Trusted ZoeCode handoff to CI tracking; no Git writes or execution authority.

Only ZoeCodeHost creates these bindings, before its normal owner-approved apply.
The durable handoff contains hashes and the advisory proposal, never edit content,
approval credentials or test output. Its hashes provide integrity, not authenticity.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from skills.evolution import ci_learning
from skills.evolution.evidence import _snapshot
from skills.evolution.runtime_store import atomic_write, check_path, read_json, write_lock
from skills.evolution.safe_evolution_proposal_engine import SafeEvolutionProposalEngine, canonical, fingerprint
from skills.evolution.service import CONTEXT_PATHS
from zoeos_integration.project_state_snapshot import ProjectStateSnapshot

HANDOFF_PATH = Path(".zoeos_runtime/evolution/executor-handoffs.json")
SCHEMA = "zoeos.evolution-executor-handoffs.v1"
MAX_HANDOFFS = 32
MAX_BYTES = 4 * 1024 * 1024
MAX_FILES = 5000
MAX_SOURCE_BYTES = 100_000_000


class EvolutionExecutorError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise EvolutionExecutorError(reason)


def _object_id(kind, raw):
    return hashlib.sha1(kind + b" " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def _blob(raw):
    return _object_id(b"blob", raw)


def _tree_id(files):
    """Reconstruct exact Git tree objects without staging or writing objects."""
    root = {}
    for path, entry in files.items():
        node = root
        parts = path.split("/")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            require(isinstance(node, dict), "evolution_tree_path_conflict")
        require(parts[-1] not in node, "evolution_tree_path_conflict")
        node[parts[-1]] = entry

    def encode(node):
        raw = b""
        for name, value in sorted(node.items(), key=lambda item: (item[0] + ("/" if isinstance(item[1], dict) else "")).encode()):
            mode, oid = ("40000", encode(value)) if isinstance(value, dict) else value
            raw += mode.encode() + b" " + name.encode() + b"\0" + bytes.fromhex(oid)
        return _object_id(b"tree", raw)

    return encode(root)


class EvolutionExecutorBridge:
    def __init__(self, project_root):
        self.root = Path(project_root).resolve()
        self.path = self.root / HANDOFF_PATH

    def lock(self):
        return write_lock(self.path)

    def _git(self, *args):
        # No shell, hooks, replacement objects, lazy object fetches or ambient Git
        # directory/index overrides. Output and time are bounded, errors omit data.
        env = {"PATH": os.environ.get("PATH", ""), "LANG": "C", "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_CONFIG_GLOBAL": os.devnull, "GIT_NO_REPLACE_OBJECTS": "1",
               "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
        with tempfile.TemporaryFile() as output:
            try:
                result = subprocess.run(
                    ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *args],
                    cwd=self.root, env=env, stdin=subprocess.DEVNULL, stdout=output,
                    stderr=subprocess.DEVNULL, timeout=10, check=False, shell=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise EvolutionExecutorError("evolution_git_read_failed") from exc
            require(result.returncode == 0, "evolution_git_read_failed")
            output.seek(0)
            raw = output.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, "evolution_git_output_limit")
        return raw

    def _repository(self, repository):
        require(isinstance(repository, str) and ci_learning.REPOSITORY.fullmatch(repository), "evolution_repository_invalid")
        require(self._git("rev-parse", "--show-toplevel").decode().strip() == str(self.root), "evolution_repository_root_mismatch")
        remote = self._git("config", "--get", "remote.origin.url").decode().strip()
        urls = {prefix + repository + suffix for prefix in
                ("https://github.com/", "git@github.com:", "ssh://git@github.com/") for suffix in ("", ".git")}
        require(remote in urls, "evolution_repository_identity_mismatch")
        config = self._git("config", "--local", "--includes", "--list").decode().lower().splitlines()
        require(not any(line.startswith("extensions.partialclone=") or re.match(r"remote\..*\.(promisor|partialclonefilter)=", line)
                        for line in config), "evolution_partial_clone_unsupported")

    def _commit(self, sha):
        require(isinstance(sha, str) and ci_learning.SHA40.fullmatch(sha), "evolution_exact_commit_required")
        require(self._git("cat-file", "-t", sha).strip() == b"commit", "evolution_commit_object_required")
        return self._git("cat-file", "-p", sha).split(b"\n\n", 1)[0].splitlines()

    def _tree(self, sha):
        header = self._commit(sha)
        rows = self._git("ls-tree", "-r", "-z", "--full-tree", sha).split(b"\0")[:-1]
        require(len(rows) <= MAX_FILES, "evolution_tree_file_limit")
        tree = {}
        for row in rows:
            meta, raw_path = row.split(b"\t", 1)
            mode, kind, blob = meta.decode().split()
            path = raw_path.decode("utf-8")
            require(kind == "blob" and mode in {"100644", "100755"}, "evolution_regular_source_required")
            require(not path.startswith("/") and all(p not in {"", ".", ".."} for p in path.split("/")), "evolution_source_path_invalid")
            tree[path] = [mode, blob]
        require([line[5:].decode() for line in header if line.startswith(b"tree ")] == [_tree_id(tree)],
                "evolution_noncanonical_tree")
        return tree

    def _workspace(self, tree, baseline, *, created=()):
        require(self._git("rev-parse", "HEAD").decode().strip() == baseline, "evolution_baseline_changed")
        # Check bytes ourselves: status/diff can invoke repository clean filters.
        total = 0
        for path, (mode, blob) in tree.items():
            target = check_path(self.root / path)
            try:
                descriptor = os.open(target, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
                with os.fdopen(descriptor, "rb") as handle:
                    info = os.fstat(handle.fileno())
                    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "evolution_regular_source_required")
                    require(total + info.st_size <= MAX_SOURCE_BYTES, "evolution_source_byte_limit")
                    raw = handle.read(MAX_SOURCE_BYTES - total + 1)
                total += len(raw)
                require(total <= MAX_SOURCE_BYTES, "evolution_source_byte_limit")
            except OSError as exc:
                raise EvolutionExecutorError("evolution_source_missing") from exc
            require(_blob(raw) == blob and ("100755" if info.st_mode & 0o111 else "100644") == mode,
                    "evolution_workspace_changed")
        untracked = self._git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0")[:-1]
        require(set(x.decode() for x in untracked) <= set(created), "evolution_untracked_source")
        index = {}
        for row in self._git("ls-files", "--stage", "-z").split(b"\0")[:-1]:
            meta, path = row.split(b"\t", 1)
            mode, blob, stage = meta.decode().split()
            require(stage == "0", "evolution_index_conflict")
            index[path.decode()] = [mode, blob]
        require(index == self._tree(baseline), "evolution_index_changed")

    def prepare(self, proposal, repository):
        proposal = deepcopy(proposal)
        require(len(canonical(proposal)) <= 256 * 1024, "evolution_proposal_byte_limit")
        require(SafeEvolutionProposalEngine.verify(proposal).ok and proposal.get("schema_version") == 2,
                "evolution_replayable_proposal_required")
        context = proposal.get("context", {})
        require(context.get("evidence_source") == "host_journal_snapshots" and
                context.get("source_snapshot") == ProjectStateSnapshot(self.root).capture(CONTEXT_PATHS),
                "evolution_proposal_source_changed")
        self._repository(repository)
        baseline = self._git("rev-parse", "HEAD").decode().strip()
        self._workspace(self._tree(baseline), baseline)
        return {"proposal": proposal, "repository": repository, "baseline_commit_sha": baseline}

    def validate_preview(self, binding, preview):
        current = self.prepare(binding["proposal"], binding["repository"])
        require(current == binding, "evolution_baseline_changed")
        tests = preview.get("test_preview")
        require(isinstance(tests, list) and tests and all(t.get("execution_performed") is False for t in tests),
                "evolution_declared_tests_required")
        tree = self._tree(binding["baseline_commit_sha"])
        for edit in preview["proposed_edits"]:
            path = edit["path"]
            mode = tree[path][0] if edit["operation"] == "update" else "100644"
            tree[path] = [mode, _blob(edit["content"].encode("utf-8"))]
        return tree

    def _read(self):
        state = read_json(self.path, MAX_BYTES)
        if state is None:
            return {"schema": SCHEMA, "records": {}}
        require(isinstance(state, dict) and set(state) == {"schema", "records", "fingerprint"}, "evolution_handoff_shape")
        digest = state.pop("fingerprint")
        require(fingerprint(state) == digest and state["schema"] == SCHEMA, "evolution_handoff_corrupt")
        require(isinstance(state["records"], dict) and len(state["records"]) <= MAX_HANDOFFS, "evolution_handoff_limit")
        for request_id, row in state["records"].items():
            require(isinstance(request_id, str) and re.fullmatch(r"zoecode_[0-9a-f]{24}", request_id), "evolution_handoff_request")
            require(isinstance(row, dict) and set(row) == {"binding", "expected_tree", "approval_digest", "receipt", "candidate_head_sha"}, "evolution_handoff_record")
            binding = row["binding"]
            require(isinstance(binding, dict) and set(binding) == {"proposal", "repository", "baseline_commit_sha"}, "evolution_handoff_binding")
            require(SafeEvolutionProposalEngine.verify(binding["proposal"]).ok and binding["proposal"].get("schema_version") == 2,
                    "evolution_handoff_proposal")
            require(isinstance(binding["repository"], str) and ci_learning.REPOSITORY.fullmatch(binding["repository"]) and
                    isinstance(binding["baseline_commit_sha"], str) and ci_learning.SHA40.fullmatch(binding["baseline_commit_sha"]), "evolution_handoff_identity")
            for key, pattern in (("expected_tree", ci_learning.SHA40), ("approval_digest", ci_learning.SHA64)):
                require(isinstance(row[key], str) and pattern.fullmatch(row[key]), "evolution_handoff_digest")
            head = row["candidate_head_sha"]
            require(head is None or isinstance(head, str) and ci_learning.SHA40.fullmatch(head), "evolution_handoff_commit")
            self._verify_receipt(request_id, row["receipt"])
        return state

    def _write(self, state):
        raw = canonical({**state, "fingerprint": fingerprint(state)}) + b"\n"
        require(len(raw) <= MAX_BYTES, "evolution_handoff_byte_limit")
        atomic_write(self.path, raw)

    @staticmethod
    def _verify_receipt(request_id, receipt):
        require(isinstance(receipt, dict), "evolution_execution_receipt_required")
        material = {k: v for k, v in receipt.items() if k != "record_hash"}
        require(fingerprint(material) == receipt.get("record_hash"), "evolution_execution_receipt_corrupt")
        require(receipt.get("request_id_sha256") == hashlib.sha256(request_id.encode()).hexdigest() and
                receipt.get("status") == "succeeded" and receipt.get("applied") is True and
                receipt.get("workspace_mutated") is True and receipt.get("error_class") is None,
                "evolution_successful_execution_required")
        tests = receipt.get("tests")
        require(isinstance(tests, list) and tests and all(isinstance(t, dict) and t.get("passed") is True and
                t.get("timed_out") is False and type(t.get("exit_code")) is int and t["exit_code"] == 0 for t in tests),
                "evolution_passed_tests_required")

    def preflight(self, request_id, binding):
        state = self._read()
        _snapshot(check_path(self.root / ".zoeos_runtime/zoecode_receipts.jsonl"), 1)
        require(request_id not in state["records"], "evolution_execution_already_retained")
        require(len(state["records"]) < MAX_HANDOFFS, "evolution_handoff_limit")
        # Reserve room for the bounded receipt and hashes before any code is applied.
        require(len(canonical(state)) + len(canonical(binding)) + 16 * 1024 <= MAX_BYTES, "evolution_handoff_byte_limit")

    def retain(self, preview, binding, expected_tree, approval, result, receipt):
        request_id = preview["request_id"]
        self._verify_receipt(request_id, receipt)
        require(result.get("safety", {}).get("explicit_approval_verified") is True, "evolution_executor_approval_required")
        expected_tests = sorted(t["test_id"] for t in preview["test_preview"])
        require(sorted(t["test_id"] for t in receipt["tests"]) == expected_tests, "evolution_execution_tests_incomplete")
        paths = sorted(hashlib.sha256(e["path"].encode()).hexdigest() for e in preview["proposed_edits"])
        require(receipt.get("committed_path_hashes") == paths, "evolution_execution_paths_mismatch")
        self._workspace(expected_tree, binding["baseline_commit_sha"], created=[e["path"] for e in preview["proposed_edits"] if e["operation"] == "create"])
        state = self._read()
        self.preflight(request_id, binding)
        state["records"][request_id] = {"binding": deepcopy(binding), "expected_tree": _tree_id(expected_tree),
                                       "approval_digest": fingerprint(approval), "receipt": deepcopy(receipt), "candidate_head_sha": None}
        self._write(state)

    def register(self, request_id, candidate_head_sha):
        with self.lock():
            state = self._read()
            require(isinstance(request_id, str) and request_id in state["records"], "evolution_applied_handoff_required")
            row = state["records"][request_id]
            binding = row["binding"]
            self._repository(binding["repository"])
            header = self._commit(candidate_head_sha)
            require([line[7:].decode() for line in header if line.startswith(b"parent ")] == [binding["baseline_commit_sha"]],
                    "evolution_candidate_parent_mismatch")
            require(_tree_id(self._tree(candidate_head_sha)) == row["expected_tree"], "evolution_candidate_tree_mismatch")
            receipts = _snapshot(check_path(self.root / ".zoeos_runtime/zoecode_receipts.jsonl"), 1)
            require(sum(r == row["receipt"] for r in receipts) == 1, "evolution_retained_receipt_missing")
            require(row["candidate_head_sha"] in (None, candidate_head_sha), "evolution_candidate_already_bound")
            # Reserve the exact commit before tracking. A crash/error after either
            # write can only retry this same binding, without executing again.
            if row["candidate_head_sha"] is None:
                row["candidate_head_sha"] = candidate_head_sha
                self._write(state)
            return ci_learning.register_change(self.root, binding["proposal"], repository=binding["repository"],
                                              baseline_commit_sha=binding["baseline_commit_sha"],
                                              candidate_head_sha=candidate_head_sha, autonomy_decision="allow")
