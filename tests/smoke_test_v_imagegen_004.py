import json, tempfile
from pathlib import Path
from skills.imagegen.reference_lock import build_reference_lock_plan
root=Path(tempfile.mkdtemp()); refs=[]
for name,data,strength in [('face',b'face',1.0),('body',b'body',0.7),('detail',b'detail',0.3)]:
    p=root/f'{name}.png'; p.write_bytes(data); refs.append({'source':str(p),'role':'identity','strength':strength})
plan=build_reference_lock_plan(refs); fusion=plan['identity']['fusion_inputs']
assert plan['schema']=='zoeos.imagegen.reference-lock.v2'
assert plan['identity']['execution_mode']=='multi_ip_adapter'
assert plan['identity']['secondary_fusion']=='enabled'
assert len(fusion)==3
assert [x['source'] for x in fusion]==[str((root/'face.png').resolve()),str((root/'body.png').resolve()),str((root/'detail.png').resolve())]
assert abs(sum(x['fusion_weight'] for x in fusion)-1.0)<1e-9
assert fusion[0]['fusion_weight']>fusion[1]['fusion_weight']>fusion[2]['fusion_weight']
zero=build_reference_lock_plan([{'source':str(root/'face.png'),'role':'identity','strength':0.0},{'source':str(root/'body.png'),'role':'identity','strength':0.0}])
assert all(abs(x['fusion_weight']-0.5)<1e-9 for x in zero['identity']['fusion_inputs'])
assert build_reference_lock_plan(refs)['fingerprint_sha256']==plan['fingerprint_sha256']
print(json.dumps({'v040_multi_identity_fusion_plan':'pass','v040_weights_normalized':'pass','v040_strength_order_preserved':'pass','v040_zero_strength_equal_fallback':'pass','v040_deterministic_fingerprint':'pass'},indent=2))
