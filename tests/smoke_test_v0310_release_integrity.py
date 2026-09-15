"""Immutable release evidence remains valid as the live project advances."""
import hashlib
import json
from pathlib import Path

from zoeos_integration.release_validation_receipt import verify_release_validation_receipt
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / 'releases/v0.31.0'
NAME = 'ZoeOS_v0.31.0_stable_step.json'
EXPECTED = '4eda5234102bf636f5f5f922893afda7b5de02a24971da8ec2f742f79adfcb6e'
HEAD = '0fd03621e77eb5330a0ec18794360f62b3dff095'
assert hashlib.sha256((RELEASE / NAME).read_bytes()).hexdigest() == EXPECTED
for line in (RELEASE / 'SHA256SUMS.txt').read_text().splitlines():
    digest, name = line.split('  ', 1)
    assert '/' not in name and '\\' not in name
    assert hashlib.sha256((RELEASE / name).read_bytes()).hexdigest() == digest
artifact = json.loads((RELEASE / NAME).read_text())
assert artifact['version'] == '0.31.0'
assert artifact['stable_lineage_predecessor'] == '0.30.14'
assert artifact['implementation_head_sha'] == HEAD
assert artifact['validation']['implementation_run_number'] == 654
assert artifact['validation']['implementation_run_id'] == 34361466931
assert artifact['validation']['implementation_result'] == 'success'
assert artifact['validation']['release_head_requires_revalidation'] is True
assert artifact['validation']['local_behavioral_cases'] == 21
assert artifact['validation']['local_ci_smoke_failures'] == 0
assert artifact['self_development']['target_complete'] is False
receipt = json.loads((RELEASE / 'IMPLEMENTATION_VALIDATION_RECEIPT.json').read_text())
verification = verify_release_validation_receipt(
    ROOT, receipt, expected_candidate_head_sha=HEAD,
    expected_repository='kalitgirl/ZoeOS', expected_workflow_name='ZoeOS runtime validation')
assert verification['valid_for_stable_packaging'], verification
assert receipt['fingerprint_sha256'] == artifact['validation']['receipt_fingerprint_sha256']
parent = ROOT / artifact['stable_baseline']['artifact']
assert hashlib.sha256(parent.read_bytes()).hexdigest() == artifact['stable_baseline']['artifact_sha256']
resolved = resolve_verified_stable_baseline(ROOT)
assert tuple(map(int, resolved['latest_stable_version'].split('.'))) >= (0, 31, 0)
assert {'0.30.14', '0.31.0'} <= {r['version'] for r in resolved['stable_lineage']['chain']}
assert tuple(map(int, json.loads((ROOT / 'ZOEOS_SYSTEM_MANIFEST.json').read_text())['version'].split('.'))) >= (0, 31, 0)
print(json.dumps({'v0310_release_checksum': 'pass', 'v0310_receipt_and_lineage': 'pass',
                  'v0310_immutable_history_forward_compatible': 'pass'}))
