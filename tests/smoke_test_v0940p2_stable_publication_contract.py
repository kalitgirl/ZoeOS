from __future__ import annotations

from pathlib import Path
import hashlib
import json
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zoeos_integration.stable_publication_contract import (
    StablePublicationContractError,
    verify_publication_contract,
)


NUMERIC = "0.94.0"
CONTRACT = "zoeos_integration/contract.json"


def _canonical(payload: dict) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _write_release(root: Path, version: str, schema: str, *, stable_base: str | None = None) -> tuple[str, str]:
    release = root / "releases" / f"v{version}"
    release.mkdir(parents=True, exist_ok=True)
    artifact = release / f"ZoeOS_v{version}_stable_step.json"
    payload = {"schema": schema, "version": version}
    if stable_base is not None:
        payload["stable_base"] = {"version": stable_base}
    artifact.write_bytes(_canonical(payload))
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    (release / "SHA256SUMS.txt").write_text(
        f"{digest}  {artifact.name}\n", encoding="utf-8"
    )
    return artifact.relative_to(root).as_posix(), digest


def _fixture(root: Path, *, maintenance_versions: tuple[str, ...] = ("0.94.0-p1",)) -> dict:
    numeric_path, numeric_digest = _write_release(
        root, NUMERIC, "zoeos.stable-step.v1"
    )
    maintenance = []
    for version in maintenance_versions:
        path, digest = _write_release(
            root,
            version,
            "zoeos.stable-maintenance-step.v1",
            stable_base=NUMERIC,
        )
        maintenance.append(
            {
                "kind": "maintenance",
                "version": version,
                "artifact": path,
                "artifact_sha256": digest,
            }
        )

    contract = {
        "schema": "zoeos.stable-publication-contract.v1",
        "contract_id": "fixture",
        "numeric_stable": {
            "kind": "numeric_stable",
            "version": NUMERIC,
            "artifact": numeric_path,
            "artifact_sha256": numeric_digest,
        },
        "maintenance_chain": maintenance,
        "publication_policy": {
            "history_mode": "append_only",
            "snapshot_mode": "immutable_per_step",
            "numeric_successor_gate": "explicit_review_after_contract_validation",
            "authority": "advisory_only",
        },
    }
    contract_path = root / CONTRACT
    contract_path.parent.mkdir(parents=True, exist_ok=True)
    contract_path.write_bytes(_canonical(contract))
    return contract


class StablePublicationContractSmokeTests(unittest.TestCase):
    def test_clean_contract_verifies_and_prepares_review_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _fixture(root)
            evidence = verify_publication_contract(root, CONTRACT)
            self.assertEqual(evidence["status"], "verified")
            self.assertEqual(evidence["maintenance_count"], 1)
            self.assertEqual(
                evidence["learning_hook"]["next_safe_action"],
                "prepare_numeric_successor_contract_candidate_for_review",
            )
            self.assertFalse(evidence["authority"]["may_promote"])
            self.assertFalse(evidence["authority"]["may_execute_commands"])

    def test_evidence_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _fixture(root)
            first = verify_publication_contract(root, CONTRACT)
            second = verify_publication_contract(root, CONTRACT)
            self.assertEqual(first, second)

    def test_tampered_numeric_artifact_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = _fixture(root)
            artifact = root / contract["numeric_stable"]["artifact"]
            artifact.write_bytes(b"tampered")
            with self.assertRaisesRegex(
                StablePublicationContractError,
                "numeric_stable|artifact_digest_mismatch",
            ):
                verify_publication_contract(root, CONTRACT)

    def test_tampered_maintenance_artifact_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = _fixture(root)
            artifact = root / contract["maintenance_chain"][0]["artifact"]
            artifact.write_bytes(b"tampered")
            with self.assertRaisesRegex(
                StablePublicationContractError,
                "artifact_digest_mismatch",
            ):
                verify_publication_contract(root, CONTRACT)

    def test_traversal_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = _fixture(root)
            contract["maintenance_chain"][0]["artifact"] = "../escape.json"
            (root / CONTRACT).write_bytes(_canonical(contract))
            with self.assertRaisesRegex(
                StablePublicationContractError,
                "noncanonical_or_traversal_path_rejected",
            ):
                verify_publication_contract(root, CONTRACT)

    def test_symlink_artifact_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = _fixture(root)
            real = root / contract["maintenance_chain"][0]["artifact"]
            target = real.with_name("target.json")
            target.write_bytes(real.read_bytes())
            real.unlink()
            try:
                real.symlink_to(target.name)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaisesRegex(
                StablePublicationContractError,
                "symlink_rejected",
            ):
                verify_publication_contract(root, CONTRACT)

    def test_maintenance_chain_gap_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _fixture(root, maintenance_versions=("0.94.0-p2",))
            with self.assertRaisesRegex(
                StablePublicationContractError,
                "maintenance_chain_not_contiguous",
            ):
                verify_publication_contract(root, CONTRACT)

    def test_policy_must_remain_append_only_and_advisory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = _fixture(root)
            contract["publication_policy"]["history_mode"] = "rewrite_allowed"
            (root / CONTRACT).write_bytes(_canonical(contract))
            with self.assertRaisesRegex(
                StablePublicationContractError,
                "publication_policy_not_fail_closed",
            ):
                verify_publication_contract(root, CONTRACT)


if __name__ == "__main__":
    unittest.main()
