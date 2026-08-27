import json
import tempfile
from pathlib import Path

from skills.imagegen.tattoo_detailing import build_tattoo_detail_plan, build_tattoo_retry_prompt, normalize_tattoo_targets
from skills.imagegen.tattoo_similarity import (
    DEFAULT_TATTOO_SIMILARITY_THRESHOLD,
    TattooSimilarityError,
    normalize_similarity_threshold,
    tattoo_retry_seed,
    tattoo_similarity_decision,
)

root = Path(tempfile.mkdtemp())
ref = root / 'tattoo-ref.png'
ref.write_bytes(b'contract-only-reference')

targets = normalize_tattoo_targets([
    {'reference_source': str(ref), 'bbox': [10, 20, 50, 60], 'description': 'geometric fox'}
])
assert targets[0]['reference_source'] == str(ref.resolve())

plan = build_tattoo_detail_plan(targets, 'portrait at a DJ booth', similarity_threshold=0.86, max_similarity_retries=3)
assert plan['schema'] == 'zoeos.imagegen.tattoo-detail.v2'
assert plan['execution'] == 'sequential_targeted_v1_inpaint_verify_retry'
assert plan['verification']['threshold'] == 0.86
assert plan['verification']['max_retries'] == 3
assert plan['verification']['fail_closed_exactness_claim'] is True
assert len(plan['fingerprint_sha256']) == 64

accepted = tattoo_similarity_decision(0.90, threshold=0.84, attempt=0, max_retries=2)
assert accepted['verified'] is True and accepted['should_retry'] is False
retry = tattoo_similarity_decision(0.70, threshold=0.84, attempt=0, max_retries=2)
assert retry['verified'] is False and retry['should_retry'] is True and retry['exhausted'] is False
exhausted = tattoo_similarity_decision(0.70, threshold=0.84, attempt=2, max_retries=2)
assert exhausted['verified'] is False and exhausted['should_retry'] is False and exhausted['exhausted'] is True

assert tattoo_retry_seed(7, 0, 1) == 3008
assert tattoo_retry_seed(7, 2, 2) == 3209
assert tattoo_retry_seed(None, 2, 2) is None
retry_prompt = build_tattoo_retry_prompt('geometric fox', 'portrait', 1)
assert 'previous tattoo still differed from the reference' in retry_prompt
assert 'exact line geometry' in retry_prompt
assert normalize_similarity_threshold(None) == DEFAULT_TATTOO_SIMILARITY_THRESHOLD

try:
    normalize_similarity_threshold(0.2)
    raise AssertionError('invalid threshold must fail')
except TattooSimilarityError as exc:
    assert 'between 0.50 and 0.99' in str(exc)

print(json.dumps({
    'v102_similarity_gate_accepts_above_threshold': 'pass',
    'v102_similarity_gate_retries_below_threshold': 'pass',
    'v102_similarity_gate_exhausts_bounded_retries': 'pass',
    'v102_retry_seed_deterministic': 'pass',
    'v102_retry_prompt_prioritizes_geometry': 'pass',
    'v102_plan_carries_verifier_contract': 'pass',
    'v102_threshold_validation': 'pass'
}, indent=2))
