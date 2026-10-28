"""Synthetic hostile-release regressions for the exact si23→si24→si25 bridge."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from skills.evolution.stable_candidate_bundle_inspector import StableCandidatePreflightError
from skills.evolution.stable_candidate_pinned_preflight import StablePinnedPreflightError
from skills.evolution.stable_legacy_si24_bridge import (
    StableLegacySi24BridgeError, inspect_pinned_legacy_si24_bridge,
)
from test_evolution_stable_candidate_preflight_si14 import (
    build_parts, build_record, sha, sums, write_zip,
)

S23 = "0.94.0-p17-si23"
S24 = "0.94.0-p17-si24"
S25 = "0.94.0-p17-si25"
P23 = f"candidate_releases/v{S23}/"
P24 = f"candidate_releases/{S24}/"
P25 = f"candidate_releases/v{S25}/"
R23 = f"ZoeOS_v{S23}_build_step.json"
R24 = f"ZoeOS_{S24}_build_step.json"
R25 = f"ZoeOS_v{S25}_build_step.json"
CORE = "source_overlay/skills/evolution/"
CHANGED = ("STABLE_INTEGRATION_WORK_ORDER.md", "stable_integration_work_order.py",
           "stable_integration_work_order_manifest.json")
NEW = "source_overlay/tests/test_evolution_stable_integration_work_order_history_si24.py"
EXTRA = "source_overlay/tests/test_evolution_stable_scoped_attempt_work_order_si25.py"


def regenerate(parts: dict[str, bytes], *, release_prefix: str | None = None,
               release_record: str | None = None):
    if release_prefix is not None and release_record is not None:
        parts[release_prefix + "SHA256SUMS.txt"] = sums({
            "CHANGELOG.txt": parts[release_prefix + "CHANGELOG.txt"],
            release_record: parts[release_prefix + release_record],
        })
    parts["SOURCE_SHA256SUMS.txt"] = sums({k:v for k,v in parts.items() if k.startswith("source_overlay/")})
    parts["BUNDLE_SHA256SUMS.txt"] = sums({k:v for k,v in parts.items() if k!="BUNDLE_SHA256SUMS.txt"})


def make_chains():
    old_src = {CORE + f: f"original {f}\n".encode() for f in CHANGED}
    old_src[CORE + "unmodified.py"] = b"# preserved\n"
    si23 = build_parts(S23, sources=old_src)
    regenerate(si23, release_prefix=P23, release_record=R23)
    src24 = {**old_src, **{CORE + f: f"improved {f}\n".encode() for f in CHANGED}, NEW:b"# tests\n"}
    si24 = {n:v for n,v in si23.items() if n not in {"SOURCE_SHA256SUMS.txt", "BUNDLE_SHA256SUMS.txt"}
            and not n.startswith("source_overlay/")}
    si24.update(src24)
    record24 = build_record(S24)
    si24[P24 + "CHANGELOG.txt"] = b"historical si24 change\n"
    si24[P24 + R24] = (json.dumps(record24,sort_keys=True)+"\n").encode()
    regenerate(si24, release_prefix=P24, release_record=R24)
    src25 = {**src24, EXTRA:b"# new tests\n"}
    si25 = build_parts(S25, sources=src25)
    return si23, si24, si25


class LegacySi24BridgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.p23, self.p24, self.p25 = (self.folder / f"si{i}.zip" for i in (23,24,25))
        self.a, self.b, self.c = make_chains()
        self.write_chain()

    def write_chain(self):
        # Update only inherited parent bindings; leave all other deliberate
        # corruption intact for fail-closed checks.
        write_zip(self.p23,self.a)
        r24 = json.loads(self.b[P24 + R24])
        r24["verified_parent_step"] = {
            "version":S23,"bundle_sha256":sha(self.p23.read_bytes()),
            "source_overlay_files_byte_identical":1,
        }
        self.b[P24 + R24] = (json.dumps(r24,sort_keys=True)+"\n").encode()
        regenerate(self.b,release_prefix=P24,release_record=R24)
        write_zip(self.p24,self.b)
        r25 = json.loads(self.c[P25 + R25])
        r25["verified_parent_step"] = {
            "version":S24,"bundle_sha256":sha(self.p24.read_bytes()),
            "artifact_sha256":sha(self.b[P24 + R24]),
            "source_overlay_files_byte_identical":5,
        }
        self.c[P25 + R25] = (json.dumps(r25,sort_keys=True)+"\n").encode()
        self.c[P25 + "SHA256SUMS.txt"] = sums({
            P25 + "CHANGELOG.txt":self.c[P25 + "CHANGELOG.txt"],
            P25 + R25:self.c[P25 + R25],
        })
        regenerate(self.c)
        write_zip(self.p25,self.c)

    def call(self, **updates):
        pins = {
            "expected_child_si25_sha256":sha(self.p25.read_bytes()),
            "legacy_si24_path":self.p24,
            "expected_legacy_si24_sha256":sha(self.p24.read_bytes()),
            "expected_si24_record_sha256":sha(self.b[P24 + R24]),
            "historical_si23_path":self.p23,
            "expected_historical_si23_sha256":sha(self.p23.read_bytes()),
            "expected_si23_record_sha256":sha(self.a[P23 + R23]),
        }
        pins.update(updates)
        return inspect_pinned_legacy_si24_bridge(self.p25, **pins)

    def rejects(self, reason, **updates):
        with self.assertRaisesRegex((StableLegacySi24BridgeError, StableCandidatePreflightError,
                                     StablePinnedPreflightError), reason):
            self.call(**updates)

    def save23(self): write_zip(self.p23,self.a)
    def save24(self): write_zip(self.p24,self.b)
    def save25(self): write_zip(self.p25,self.c)

    def test_complete_chain_passes_and_is_deterministic(self):
        result = self.call()
        self.assertEqual(result,self.call())
        self.assertEqual(result["versions"],[S23,S24,S25])
        self.assertEqual(result["source_file_counts"],{"si23":4,"si24":5,"si25":6})
        self.assertEqual(result["state"],"historical_chain_verified_owner_review_required")
        self.assertTrue(all(v is False for v in result["authority"].values()))
        self.assertIs(result["learning_hook"]["memory_written"],False)

    def test_all_three_external_archive_pins_required(self):
        for field in ("expected_child_si25_sha256","expected_legacy_si24_sha256",
                      "expected_historical_si23_sha256"):
            with self.subTest(field=field): self.rejects("host_digest_pin_mismatch",**{field:"f"*64})

    def test_both_record_pins_must_match(self):
        for field in ("expected_si24_record_sha256","expected_si23_record_sha256"):
            with self.subTest(field=field): self.rejects("historical_build_record_pin_mismatch",**{field:"f"*64})

    def test_invalid_record_pins_rejected(self):
        for value in (None,True,123,"F"*64,"a"*63):
            with self.subTest(value=value):
                self.rejects("si23_record_pin_invalid",expected_si23_record_sha256=value)

    def test_nonabsolute_host_path_rejected(self):
        self.rejects("path_not_absolute",legacy_si24_path=Path("relative.zip"))

    def test_host_symlink_rejected(self):
        link=self.folder/"alias.zip";link.symlink_to(self.p24)
        self.rejects("source_read_failed",legacy_si24_path=link)

    def test_raw_si24_bundle_tampering_rejected(self):
        self.b["README.txt"]=b"tamper without rehash\n";self.save24()
        self.rejects("raw_bundle_checksum_mismatch")

    def test_raw_si23_source_tampering_rejected(self):
        self.a[CORE+"unmodified.py"]=b"changed without rehash\n";self.save23()
        self.rejects("raw_bundle_checksum_mismatch")

    def test_raw_si24_source_coverage_error(self):
        self.b[CORE+"unexpected.py"]=b"# injected\n"
        self.b["BUNDLE_SHA256SUMS.txt"]=sums({k:v for k,v in self.b.items() if k!="BUNDLE_SHA256SUMS.txt"})
        self.save24();self.rejects("raw_source_coverage_invalid")

    def test_si24_manifest_release_wrong_digest(self):
        self.b[P24+"SHA256SUMS.txt"]=self.b[P24+"SHA256SUMS.txt"].replace(b"a",b"b",1)
        self.b["BUNDLE_SHA256SUMS.txt"]=sums({k:v for k,v in self.b.items() if k!="BUNDLE_SHA256SUMS.txt"})
        self.save24();self.rejects("raw_release_checksum_mismatch|manifest_line_invalid")

    def test_release_manifest_alias_rejected(self):
        self.b[P24+"SHA256SUMS.txt"]=self.b[P24+"SHA256SUMS.txt"].replace(b"CHANGELOG.txt",b"./CHANGELOG.txt")
        self.b["BUNDLE_SHA256SUMS.txt"]=sums({k:v for k,v in self.b.items() if k!="BUNDLE_SHA256SUMS.txt"})
        self.save24();self.rejects("manifest_path_invalid_or_duplicate")

    def test_unknown_historical_release_record_rejected(self):
        self.b["candidate_releases/v0.94.0-p17-si22/extra.txt"]=b"garbage\n"
        regenerate(self.b);self.save24()
        self.rejects("unexpected_historical_release_members")

    def test_inherited_release_metadata_cannot_be_changed(self):
        self.b[P23+"CHANGELOG.txt"]=b"altered old history\n"
        regenerate(self.b);self.save24()
        self.rejects("inherited_si23_release_metadata_mismatch")

    def test_inherited_manifest_cannot_be_changed(self):
        self.b[P23+"SHA256SUMS.txt"]+=b"\n"
        regenerate(self.b);self.save24()
        self.rejects("inherited_si23_release_metadata_mismatch")

    def test_extra_parent_source_change_fails(self):
        self.b[CORE+"unmodified.py"]=b"unauthorized additional change\n"
        regenerate(self.b);self.save24()
        self.rejects("si23_to_si24_source_change_scope_unexpected")

    def test_missing_documented_si24_source_change_fails(self):
        self.b[CORE+CHANGED[0]]=self.a[CORE+CHANGED[0]]
        regenerate(self.b);self.save24()
        self.rejects("si23_to_si24_source_change_scope_unexpected")

    def test_missing_documented_si24_added_test_fails(self):
        self.b.pop(NEW)
        regenerate(self.b);self.save24()
        self.rejects("si23_to_si24_source_change_scope_unexpected")

    def test_injected_parent_source_fails(self):
        self.b[CORE+"rogue.py"]=b"# rogue\n"
        regenerate(self.b);self.save24()
        self.rejects("si23_to_si24_source_change_scope_unexpected")

    def test_new_child_source_regression_fails(self):
        self.c[CORE+"unmodified.py"]=b"altered by child\n"
        regenerate(self.c);self.save25()
        self.rejects("si24_source_regressed_in_si25")

    def test_si24_record_cannot_increase_authority(self):
        record=json.loads(self.b[P24+R24]);record["authority"]["may_merge"]=True
        self.b[P24+R24]=(json.dumps(record,sort_keys=True)+"\n").encode()
        regenerate(self.b,release_prefix=P24,release_record=R24)
        self.save24();self.rejects("authority_invalid")

    def test_si24_parent_binding_rejected(self):
        record=json.loads(self.b[P24+R24]);record["verified_parent_step"]["source_overlay_files_byte_identical"]=0
        self.b[P24+R24]=(json.dumps(record,sort_keys=True)+"\n").encode()
        regenerate(self.b,release_prefix=P24,release_record=R24)
        self.save24();self.rejects("si24_parent_binding_invalid")

    def test_si24_boolean_count_rejected(self):
        record=json.loads(self.b[P24+R24]);record["verified_parent_step"]["source_overlay_files_byte_identical"]=True
        self.b[P24+R24]=(json.dumps(record,sort_keys=True)+"\n").encode()
        regenerate(self.b,release_prefix=P24,release_record=R24)
        self.save24();self.rejects("si24_parent_binding_invalid")

    def test_si25_parent_binding_rejected(self):
        record=json.loads(self.c[P25+R25]);record["verified_parent_step"]["artifact_sha256"]="f"*64
        self.c[P25+R25]=(json.dumps(record,sort_keys=True)+"\n").encode()
        self.c[P25+"SHA256SUMS.txt"]=sums({P25+"CHANGELOG.txt":self.c[P25+"CHANGELOG.txt"],P25+R25:self.c[P25+R25]})
        regenerate(self.c);self.save25()
        self.rejects("si25_parent_binding_invalid")

    def test_duplicate_build_record_key_rejected(self):
        self.b[P24+R24]=self.b[P24+R24].replace(b'"version":',b'"version": "bad", "version":',1)
        regenerate(self.b,release_prefix=P24,release_record=R24)
        self.save24();self.rejects("duplicate_build_record_json_key")

    def test_reject_future_si26_as_si25(self):
        r25=json.loads(self.c[P25+R25]);r25["version"]="0.94.0-p17-si26"
        self.c[P25+R25]=(json.dumps(r25,sort_keys=True)+"\n").encode()
        self.c[P25+"SHA256SUMS.txt"]=sums({P25+"CHANGELOG.txt":self.c[P25+"CHANGELOG.txt"],P25+R25:self.c[P25+R25]})
        regenerate(self.c);self.save25()
        self.rejects("record_version_path_mismatch")

    def test_other_release_layout_not_eligible_for_legacy_bridge(self):
        # Adding even one alternative canonical record is not permitted.
        self.b[f"candidate_releases/v{S24}/ZoeOS_v{S24}_build_step.json"] = self.b[P24+R24]
        regenerate(self.b)
        self.save24()
        self.rejects("unexpected_historical_release_members")


if __name__ == "__main__":
    unittest.main()
