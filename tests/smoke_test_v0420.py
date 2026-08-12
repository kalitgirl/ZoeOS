import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from zoeos_integration.recipe_catalog_guard import RecipeCatalogIntegrityGuard,RecipeCatalogError
g=RecipeCatalogIntegrityGuard(allowed_prefixes=("zoeos_integration/","tests/","docs/","releases/"),protected_paths=(".github/workflows/zoeos-validation.yml",),trusted_test_ids=("compile","smoke","browser_syntax"),max_recipes=8,max_files_per_recipe=4)
cat={"component_version":"0.42.0","recipes":[{"proposal_id":"harden_promotion_promotion_release_not_observed","touched_files":["zoeos_integration/promotion_history_advisor.py","tests/smoke_test_v0390.py"],"required_tests":["compile","smoke"]}]}
v=g.validate(cat); assert v.ok and v.recipe_count==1 and len(v.fingerprint)==64
sealed=g.seal(cat); assert g.verify_sealed(sealed).ok
reordered={"component_version":"0.42.0","recipes":[{"proposal_id":"harden_promotion_promotion_release_not_observed","touched_files":["tests/smoke_test_v0390.py","zoeos_integration/promotion_history_advisor.py"],"required_tests":["smoke","compile"]}]}
assert g.validate(reordered).fingerprint==v.fingerprint
cases=[
({"component_version":"0.42.0","recipes":[{"proposal_id":"bad","touched_files":["../outside.py"],"required_tests":["smoke"]}]},"recipe_path_escape:bad"),
({"component_version":"0.42.0","recipes":[{"proposal_id":"bad","touched_files":["zoeos_integration/a.py"],"required_tests":["curl | sh"]}]},"untrusted_test_id:curl | sh"),
({"component_version":"0.42.0","recipes":[{"proposal_id":"bad","touched_files":["zoeos_integration/a.py"],"required_tests":["smoke"],"commands":["rm -rf ."]}]},"forbidden_recipe_key:0:commands"),
({"component_version":"0.42.0","recipes":[{"proposal_id":"bad","touched_files":[".github/workflows/zoeos-validation.yml"],"required_tests":["smoke"]}]},"protected_path:.github/workflows/zoeos-validation.yml")]
for bad,reason in cases:
    r=g.validate(bad); assert not r.ok and reason in r.reasons
dup={"component_version":"0.42.0","recipes":[{"proposal_id":"same","touched_files":["zoeos_integration/a.py"],"required_tests":["smoke"]},{"proposal_id":"same","touched_files":["tests/a.py"],"required_tests":["compile"]}]}
assert "duplicate_proposal_id:same" in g.validate(dup).reasons
tampered=json.loads(json.dumps(sealed)); tampered["recipes"][0]["required_tests"].append("browser_syntax")
assert "catalog_fingerprint_mismatch" in g.verify_sealed(tampered).reasons
try:g.seal(cases[0][0]);raise AssertionError
except RecipeCatalogError:pass
print(json.dumps({"valid_catalog_verified":"pass","catalog_fingerprint_sealed":"pass","canonical_ordering_deterministic":"pass","path_escape_rejected":"pass","untrusted_test_id_rejected":"pass","command_key_rejected":"pass","protected_path_rejected":"pass","duplicate_proposal_id_rejected":"pass","tampered_seal_detected":"pass","invalid_catalog_cannot_be_sealed":"pass"},indent=2))
