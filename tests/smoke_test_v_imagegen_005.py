import json, tempfile
from pathlib import Path
from skills.imagegen.reference_lock import build_reference_lock_plan
from skills.imagegen.runner import ImageRequest, ReferenceImage, plan_request
from skills.imagegen.local_backend import LocalModelConfig, LocalBackendError

root=Path(tempfile.mkdtemp())
style_a=root/'style_a.png'; style_b=root/'style_b.png'; comp_a=root/'comp_a.png'; comp_b=root/'comp_b.png'
for p,data in ((style_a,b'sa'),(style_b,b'sb'),(comp_a,b'ca'),(comp_b,b'cb')): p.write_bytes(data)
plan=build_reference_lock_plan([
 {'source':str(style_a),'role':'style','strength':0.8},
 {'source':str(style_b),'role':'style','strength':0.2},
 {'source':str(comp_a),'role':'composition','strength':0.6},
 {'source':str(comp_b),'role':'composition','strength':0.9},
])
assert plan['schema']=='zoeos.imagegen.reference-lock.v3'
assert plan['style']['execution_mode']=='multi_style_ip_adapter'
assert abs(plan['style']['fusion_weight_sum']-1.0)<1e-9
assert plan['style']['fusion_inputs'][0]['source']==str(style_a.resolve())
assert plan['composition']['primary']['source']==str(comp_b.resolve())
assert plan['composition']['secondary'][0]['source']==str(comp_a.resolve())
assert plan['composition']['secondary_fusion']=='planned_not_executed'

style_req=ImageRequest(prompt='fashion portrait',references=(ReferenceImage(str(style_a),'style',0.8),))
assert plan_request(style_req,providers=['local'],env={'ZOEIMAGEGEN_MODEL_PATH':str(root)})['ok'] is False
assert plan_request(style_req,providers=['local'],env={'ZOEIMAGEGEN_MODEL_PATH':str(root),'ZOEIMAGEGEN_STYLE_ADAPTER_PATH':str(root)})['ok'] is True

comp_req=ImageRequest(prompt='two boats side by side',references=(ReferenceImage(str(comp_a),'composition',0.9),))
assert plan_request(comp_req,providers=['local'],env={'ZOEIMAGEGEN_MODEL_PATH':str(root),'ZOEIMAGEGEN_CONTROLNET_PATH':str(root)})['ok'] is False
assert plan_request(comp_req,providers=['local'],env={'ZOEIMAGEGEN_MODEL_PATH':str(root),'ZOEIMAGEGEN_CONTROLNET_PATH':str(root),'ZOEIMAGEGEN_CONTROLNET_PIPELINE_CLASS':'StableDiffusionControlNetPipeline'})['ok'] is True

try:
    LocalModelConfig(model_path=str(root),controlnet_path=str(root)).validate(); raise AssertionError('controlnet pipeline class should be required')
except LocalBackendError as exc: assert 'CONTROLNET_PIPELINE_CLASS' in str(exc)

print(json.dumps({'v050_style_fusion_separate':'pass','v050_composition_primary_deterministic':'pass','v050_secondary_composition_preserved':'pass','v050_style_capability_truthful':'pass','v050_composition_capability_truthful':'pass','v050_controlnet_pipeline_required':'pass'},indent=2))
