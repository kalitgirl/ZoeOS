"""v0.32.0 release evidence is immutable and forward-compatible."""
import hashlib, json
from pathlib import Path
from zoeos_integration.release_validation_receipt import verify_release_validation_receipt
from zoeos_integration.stable_baseline import resolve_verified_stable_baseline
ROOT=Path(__file__).resolve().parents[1]
REL=ROOT/'releases/v0.32.0'; NAME='ZoeOS_v0.32.0_stable_step.json'
artifact=json.loads((REL/NAME).read_text())
assert artifact['version']=='0.32.0'
assert artifact['stable_lineage_predecessor']=='0.31.0'
assert artifact['implementation_head_sha']=='5418e21951ad98ebd1c8d55f3e1b6860b5e47619'
assert artifact['validation']['implementation_run_number']==672
assert artifact['validation']['implementation_result']=='success'
assert artifact['validation']['release_head_requires_revalidation'] is True
for line in (REL/'SHA256SUMS.txt').read_text().splitlines():
    digest,name=line.split('  ',1)
    assert '/' not in name and '\\' not in name
    assert hashlib.sha256((REL/name).read_bytes()).hexdigest()==digest
receipt=json.loads((REL/'IMPLEMENTATION_VALIDATION_RECEIPT.json').read_text())
check=verify_release_validation_receipt(ROOT,receipt,expected_candidate_head_sha=artifact['implementation_head_sha'],expected_repository='kalitgirl/ZoeOS',expected_workflow_name='ZoeOS runtime validation')
assert check['valid_for_stable_packaging'],check
assert receipt['fingerprint_sha256']==artifact['validation']['receipt_fingerprint_sha256']
parent=ROOT/artifact['stable_baseline']['artifact']
assert hashlib.sha256(parent.read_bytes()).hexdigest()==artifact['stable_baseline']['artifact_sha256']
resolved=resolve_verified_stable_baseline(ROOT)
assert tuple(map(int,resolved['latest_stable_version'].split('.'))) >= (0,32,0)
manifest=json.loads((ROOT/'ZOEOS_SYSTEM_MANIFEST.json').read_text())
assert tuple(map(int,manifest['version'].split('.'))) >= (0,32,0)
assert manifest['cognitive_core']['bounded_validation_execution_receipts'] is True
print(json.dumps({'v0320_release_checksum':'pass','v0320_receipt_and_lineage':'pass','v0320_forward_compatible':'pass'}))
