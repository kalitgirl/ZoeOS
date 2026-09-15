import json

from skills.imagegen.tattoo_alignment import (
    DEFAULT_ALIGNMENT_MAX_CANDIDATES,
    alignment_search_contract,
    build_alignment_candidates,
    select_best_alignment_candidate,
    tattoo_alignment_status,
)

candidates = build_alignment_candidates()
assert len(candidates) == DEFAULT_ALIGNMENT_MAX_CANDIDATES
assert candidates[0]["transform_cost"] == 0.0
assert candidates[0]["rotation_degrees"] == 0.0
assert candidates[0]["aspect_x"] == 1.0
assert candidates[0]["shear_x"] == 0.0
assert candidates[0]["keystone"] == 0.0
assert all(candidate["mirror"] is False for candidate in candidates)

contract = alignment_search_contract()
assert contract["schema"] == "zoeos.imagegen.tattoo-alignment-contract.v1"
assert contract["identity_candidate_first"] is True
assert contract["mirror_allowed"] is False
assert contract["full_cylindrical_unwrap"] is False
assert contract["candidate_count"] == DEFAULT_ALIGNMENT_MAX_CANDIDATES
assert len(contract["fingerprint_sha256"]) == 64
assert alignment_search_contract()["fingerprint_sha256"] == contract["fingerprint_sha256"]

best = select_best_alignment_candidate([
    {"candidate": {"candidate_index": 0, "transform_cost": 0.0}, "score": 0.80},
    {"candidate": {"candidate_index": 1, "transform_cost": 1.0}, "score": 0.91},
])
assert best["score"] == 0.91 and best["candidate"]["candidate_index"] == 1

tie = select_best_alignment_candidate([
    {"candidate": {"candidate_index": 3, "transform_cost": 2.0}, "score": 0.90},
    {"candidate": {"candidate_index": 0, "transform_cost": 0.0}, "score": 0.90},
])
assert tie["candidate"]["candidate_index"] == 0

status = tattoo_alignment_status()
assert status["offline"] is True
assert status["mirror_allowed"] is False
assert status["full_cylindrical_unwrap"] is False

print(json.dumps({
    "v103_alignment_grid_deterministic": "pass",
    "v103_identity_transform_first": "pass",
    "v103_mirroring_forbidden": "pass",
    "v103_alignment_contract_fingerprinted": "pass",
    "v103_best_score_selected": "pass",
    "v103_tie_prefers_lower_transform_cost": "pass",
    "v103_cylindrical_unwrap_not_falsely_claimed": "pass"
}, indent=2))
