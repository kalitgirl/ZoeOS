import json
import tempfile
from pathlib import Path

from skills.imagegen.benchmark import CRITERIA, benchmark_definition, evaluate_scorecard, v1_acceptance_status
from skills.imagegen.model_profiles import get_profile, list_profiles, preferred_stack_status, profile_status
from skills.imagegen.v1_editor import V1EditorConfig, V1EditorError, v1_editor_status

root = Path(tempfile.mkdtemp())

profiles = list_profiles()
assert {p['profile_id'] for p in profiles} >= {'qwen-image', 'qwen-image-edit', 'sd35-large-compat'}
assert get_profile('qwen-image').license_id == 'Apache-2.0'
assert get_profile('qwen-image-edit').pipeline_class == 'QwenImageEditPipeline'
assert get_profile('qwen-image').preferred is True
assert get_profile('sd35-large-compat').preferred is False

missing = profile_status('qwen-image', env={})
assert missing['ready'] is False and 'ZOEIMAGEGEN_QWEN_IMAGE_PATH' in missing['blockers'][0]
ready = profile_status('qwen-image', env={'ZOEIMAGEGEN_QWEN_IMAGE_PATH': str(root)})
assert ready['ready'] is True and ready['automatic_download'] is False
stack = preferred_stack_status(env={'ZOEIMAGEGEN_QWEN_IMAGE_PATH': str(root), 'ZOEIMAGEGEN_QWEN_IMAGE_EDIT_PATH': str(root)})
assert stack['ready'] is True and stack['zero_mandatory_external_apis'] is True

bench = benchmark_definition()
assert bench['version'] == '1.0.0'
assert len(bench['cases']) >= 8
assert bench['requires_real_local_inference_for_release_quality_claim'] is True
passing_scores = {key: min(1.0, value + 0.05) for key, value in CRITERIA.items()}
passed = evaluate_scorecard(passing_scores, profile_id='qwen-v1')
assert passed['passed'] is True and passed['release_quality_verified'] is True
failed = evaluate_scorecard({'likeness': 1.0}, profile_id='incomplete')
assert failed['passed'] is False and failed['complete'] is False and failed['missing']
accept = v1_acceptance_status(scorecard=passing_scores, profile_ready=True, offline_runtime_ready=True, contract_tests_green=True)
assert accept['accepted'] is True and accept['truthful_release_state'] == 'verified_v1'
unverified = v1_acceptance_status(scorecard={}, profile_ready=True, offline_runtime_ready=True, contract_tests_green=True)
assert unverified['accepted'] is False and unverified['truthful_release_state'] == 'v1_code_complete_quality_unverified'

cfg = V1EditorConfig(inpaint_model_path=str(root), identity_adapter_path=str(root), style_adapter_path=str(root))
cfg.validate()
try:
    V1EditorConfig(inpaint_model_path=str(root), controlnet_path=str(root)).validate()
    raise AssertionError('inpaint ControlNet must require an explicit pipeline class')
except V1EditorError as exc:
    assert 'INPAINT_CONTROLNET_PIPELINE_CLASS' in str(exc)
status = v1_editor_status(env={'ZOEIMAGEGEN_INPAINT_MODEL_PATH': str(root), 'ZOEIMAGEGEN_INPAINT_IP_ADAPTER_PATH': str(root), 'ZOEIMAGEGEN_INPAINT_STYLE_ADAPTER_PATH': str(root)})
assert status['ready'] is True and status['multi_reference'] is True and status['composition_conditioning'] is False
comp_status = v1_editor_status(env={'ZOEIMAGEGEN_INPAINT_MODEL_PATH': str(root), 'ZOEIMAGEGEN_INPAINT_CONTROLNET_PATH': str(root), 'ZOEIMAGEGEN_INPAINT_CONTROLNET_PIPELINE_CLASS': 'StableDiffusionControlNetInpaintPipeline'})
assert comp_status['ready'] is True and comp_status['composition_conditioning'] is True

print(json.dumps({
    'v100_qwen_profiles_locked': 'pass',
    'v100_profiles_never_auto_download': 'pass',
    'v100_preferred_stack_offline_contract': 'pass',
    'v100_benchmark_definition': 'pass',
    'v100_incomplete_benchmark_fails_closed': 'pass',
    'v100_verified_acceptance_requires_all_gates': 'pass',
    'v100_multi_reference_editor_config': 'pass',
    'v100_composition_editor_config': 'pass'
}, indent=2))
