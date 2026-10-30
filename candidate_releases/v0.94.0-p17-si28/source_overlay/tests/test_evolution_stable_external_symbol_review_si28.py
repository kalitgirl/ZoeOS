"""Hostile synthetic regression cases; never execute supplied Python blobs."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skills.evolution.stable_external_symbol_review import (
    StableExternalSymbolReviewError,
    git_blob_sha1,
    prepare_pinned_external_symbol_review,
    review_external_blob_symbols,
)

REPO = "kalitgirl/ZoeOS"
COMMIT = "a" * 40


def sample(code=b"class Target: pass\n", names=None):
    required = {"hostmod": ["Target"] if names is None else names}
    return dict(required_external_symbols=required,
                supplied_source_bytes={"hostmod": code},
                host_git_blob_sha1={"hostmod": git_blob_sha1(code)},
                repository=REPO, host_observed_commit_sha1=COMMIT)


class ExternalSymbolReviewTests(unittest.TestCase):
    def reject(self, inputs, reason):
        with self.assertRaisesRegex(StableExternalSymbolReviewError, reason):
            review_external_blob_symbols(**inputs)

    def test_blob_git_framing_known_sha(self):
        self.assertEqual(git_blob_sha1(b"hello\n"),
                         hashlib.sha1(b"blob 6\0hello\n").hexdigest())

    def test_simple_class_present(self):
        out = review_external_blob_symbols(**sample())
        self.assertEqual(out["state"], "static_external_declarations_found_owner_review_required")
        self.assertEqual(out["blob_observations"][0]["statically_declared_symbols"], ["Target"])
        self.assertFalse(out["authority"]["may_execute_commands"])
        self.assertFalse(out["learning_review_hook"]["memory_write_permitted"])

    def test_function_and_async_function_present(self):
        data = sample(b"def fun(): pass\nasync def coro(): pass\n", ["fun", "coro"])
        self.assertEqual(review_external_blob_symbols(**data)["missing_declarations"], {})

    def test_assignment_and_annotated_value(self):
        data = sample(b"X, Y = 1, 2\nA = 1\nB: int = 2\n", ["A", "B"])
        self.assertFalse(review_external_blob_symbols(**data)["missing_declarations"])

    def test_missing_symbol_blocks(self):
        out = review_external_blob_symbols(**sample(b"OTHER=3\n"))
        self.assertEqual(out["state"], "blocked_missing_or_unreviewable_external_symbols")
        self.assertEqual(out["missing_declarations"], {"hostmod": ["Target"]})

    def test_missing_module_blocks(self):
        data = sample()
        data["supplied_source_bytes"] = {}
        data["host_git_blob_sha1"] = {}
        self.assertEqual(review_external_blob_symbols(**data)["missing_external_modules"], ["hostmod"])

    def test_imported_reexport_does_not_get_free_pass(self):
        data = sample(b"from downstream import Target\n")
        out = review_external_blob_symbols(**data)
        self.assertEqual(out["imported_reexports_unverified"], {"hostmod": ["Target"]})
        self.assertEqual(out["missing_declarations"], {})
        self.assertIn("blocked", out["state"])

    def test_conditional_definition_not_proven(self):
        data = sample(b"if False:\n    class Target: pass\n")
        self.assertEqual(review_external_blob_symbols(**data)["missing_declarations"], {"hostmod": ["Target"]})

    def test_annotation_only_not_proven(self):
        data = sample(b"Target: object\n")
        self.assertEqual(review_external_blob_symbols(**data)["missing_declarations"], {"hostmod": ["Target"]})

    def test_method_not_an_export(self):
        data = sample(b"class Other:\n    def Target(self): pass\n")
        self.assertIn("Target", review_external_blob_symbols(**data)["missing_declarations"]["hostmod"])

    def test_nested_function_not_an_export(self):
        data = sample(b"def helper():\n    def Target(): pass\n")
        self.assertIn("Target", review_external_blob_symbols(**data)["missing_declarations"]["hostmod"])

    def test_import_inventory_advisory(self):
        data = sample(b"import json\nfrom .cache import X\nclass Target: pass\n")
        out = review_external_blob_symbols(**data)
        self.assertEqual(out["blob_observations"][0]["observed_other_imports_not_resolved"], [".cache", "json"])

    def test_tampered_source_bytes_rejected(self):
        data = sample()
        data["supplied_source_bytes"]["hostmod"] += b"# tampered\n"
        self.reject(data, "blob_digest_mismatch")

    def test_uppercase_pin_rejected(self):
        data = sample()
        data["host_git_blob_sha1"]["hostmod"] = "F" * 40
        self.reject(data, "blob_pin_invalid")

    def test_bad_commit_pin_rejected(self):
        data = sample()
        data["host_observed_commit_sha1"] = "main"
        self.reject(data, "commit_pin_invalid")

    def test_bad_repository_rejected(self):
        for repo in ["../evil", "owner/../repo", "owner/name/extra", "", "owner/.hidden"]:
            with self.subTest(repo=repo):
                data = sample()
                data["repository"] = repo
                self.reject(data, "repository_invalid")

    def test_bad_mapping_rejected(self):
        data = sample()
        data["host_git_blob_sha1"] = []
        self.reject(data, "mapping_type_invalid")

    def test_bad_symbol_rejected(self):
        data = sample(names=["valid", "not-valid"])
        self.reject(data, "external_dependency_shape_invalid")

    def test_duplicate_symbol_rejected(self):
        data = sample(names=["Target", "Target"])
        self.reject(data, "duplicate_required_symbol")

    def test_unexpected_blob_rejected(self):
        data = sample()
        data["supplied_source_bytes"]["stranger"] = b"x=1\n"
        data["host_git_blob_sha1"]["stranger"] = git_blob_sha1(b"x=1\n")
        self.reject(data, "unexpected_or_unpinned_blob")

    def test_pin_without_bytes_rejected(self):
        data = sample()
        data["supplied_source_bytes"].clear()
        self.reject(data, "unexpected_or_unpinned_blob")

    def test_blob_over_limit_rejected(self):
        data = sample()
        data["supplied_source_bytes"]["hostmod"] = b"#" * (1024 * 1024 + 1)
        self.reject(data, "blob_type_or_size_invalid")

    def test_blob_type_rejected(self):
        data = sample()
        data["supplied_source_bytes"]["hostmod"] = "not bytes"
        self.reject(data, "total_blob_bytes_exceeded")

    def test_invalid_utf8_rejected(self):
        self.reject(sample(b"\xff\xfe"), "invalid_python_blob")

    def test_invalid_syntax_rejected(self):
        self.reject(sample(b"def (:\n"), "invalid_python_blob")

    def test_no_required_modules_rejected(self):
        data = sample()
        data["required_external_symbols"] = {}
        self.reject(data, "module_count_invalid")

    def test_more_than_128_modules_rejected(self):
        data = sample()
        data["required_external_symbols"] = {f"host{i}": ["X"] for i in range(129)}
        self.reject(data, "module_count_invalid")

    def test_multiple_modules_deterministic_order(self):
        data = sample()
        data["required_external_symbols"]["second"] = ["ok"]
        data["supplied_source_bytes"]["second"] = b"def ok(): pass\n"
        data["host_git_blob_sha1"]["second"] = git_blob_sha1(b"def ok(): pass\n")
        out = review_external_blob_symbols(**data)
        self.assertEqual([r["module"] for r in out["blob_observations"]], ["hostmod", "second"])
        reverse = {**data, "required_external_symbols": dict(reversed(list(data["required_external_symbols"].items()))),
                   "supplied_source_bytes": dict(reversed(list(data["supplied_source_bytes"].items()))),
                   "host_git_blob_sha1": dict(reversed(list(data["host_git_blob_sha1"].items())))}
        self.assertEqual(review_external_blob_symbols(**reverse), out)

    def test_report_fingerprint_is_stable(self):
        data = sample()
        a = review_external_blob_symbols(**data)
        b = review_external_blob_symbols(**copy.deepcopy(data))
        self.assertEqual(a["report_fingerprint_sha256"], b["report_fingerprint_sha256"])
        self.assertEqual(len(a["report_fingerprint_sha256"]), 64)

    def test_not_executed_from_blob(self):
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / "UNTRUSTED_EXECUTION"
            code = f"from pathlib import Path\nPath({str(marker)!r}).write_text('BAD')\nclass Target: pass\n".encode()
            self.assertIn("statically_declared_symbols", review_external_blob_symbols(**sample(code))["blob_observations"][0])
            self.assertFalse(marker.exists())

    def test_wrapper_calls_pinned_inventory_before_review(self):
        import skills.evolution.stable_external_symbol_review as impl
        data = sample()
        with patch.object(impl, "prepare_pinned_import_readiness", return_value={
            "external_dependencies": data["required_external_symbols"],
            "candidate_sha256": "c" * 64,
            "parent_sha256": "d" * 64,
            "candidate_version": "0.94.0-p17-si27",
            "report_fingerprint_sha256": "f" * 64,
        }) as mocked:
            out = prepare_pinned_external_symbol_review(
                candidate_path=Path("/does-not-exist/child.zip"),
                expected_candidate_sha256="c" * 64,
                parent_path=Path("/does-not-exist/parent.zip"),
                expected_parent_sha256="d" * 64,
                supplied_source_bytes=data["supplied_source_bytes"],
                host_git_blob_sha1=data["host_git_blob_sha1"],
                repository=REPO, host_observed_commit_sha1=COMMIT,
            )
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(out["candidate_version"], "0.94.0-p17-si27")
        self.assertEqual(out["pinned_inventory_report_sha256"], "f" * 64)
        self.assertFalse(out["authority"]["may_promote"])

    def test_wrapper_propagates_failed_lineage_gate(self):
        import skills.evolution.stable_external_symbol_review as impl
        with patch.object(impl, "prepare_pinned_import_readiness", side_effect=ValueError("lineage invalid")):
            with self.assertRaisesRegex(ValueError, "lineage invalid"):
                prepare_pinned_external_symbol_review(
                    candidate_path=Path("/tmp/c.zip"), expected_candidate_sha256="c" * 64,
                    parent_path=Path("/tmp/p.zip"), expected_parent_sha256="d" * 64,
                    supplied_source_bytes=sample()["supplied_source_bytes"],
                    host_git_blob_sha1=sample()["host_git_blob_sha1"],
                    repository=REPO, host_observed_commit_sha1=COMMIT,
                )

if __name__ == "__main__":
    unittest.main()
