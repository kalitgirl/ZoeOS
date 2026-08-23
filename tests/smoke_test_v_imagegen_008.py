import json, tempfile
from pathlib import Path

from skills.imagegen.quality_intelligence import (
    QualityMetrics,
    build_targeted_repair_plan,
    evaluate_reference_scores,
    score_quality_metrics,
    semantic_detector_status,
)

high = score_quality_metrics(QualityMetrics(
    width=1536, height=1536, entropy=7.1, contrast=58.0, edge_energy=29.0,
    clipped_black=0.01, clipped_white=0.01,
))
low = score_quality_metrics(QualityMetrics(
    width=256, height=256, entropy=1.2, contrast=4.0, edge_energy=1.0,
    clipped_black=0.35, clipped_white=0.30,
))
assert high['score'] > 0.8
assert low['score'] < 0.35
assert any(d['kind']=='blur' for d in low['defects'])
assert high['fingerprint_sha256'] == score_quality_metrics(high['metrics'])['fingerprint_sha256']

refs = [
    {'source':'face-a.png','role':'identity','strength':1.0},
    {'source':'face-b.png','role':'identity','strength':0.9},
]
reports = [
    {'score':0.92,'minimum_score':0.55,'defects':[]},
    {'score':0.30,'minimum_score':0.55,'defects':[{'kind':'blur','severity':'high','scope':'global'}]},
]
quality = evaluate_reference_scores(refs, reports)
assert quality['accepted_count'] == 1 and quality['rejected_count'] == 1
assert quality['accepted'][0]['source'] == 'face-a.png'
assert quality['accepted'][0]['strength'] < 1.0
assert quality['rejected'][0]['source'] == 'face-b.png'

regional = build_targeted_repair_plan([
    {'kind':'hand','bbox':[100,120,180,240],'confidence':0.94},
    {'kind':'text','bbox':[300,80,500,150],'confidence':0.88},
])
assert regional['strategy'] == 'targeted_inpaint'
assert len(regional['targeted_tasks']) == 2
assert regional['targeted_tasks'][0]['bbox'][0] < 100
assert regional['automatic_execution'] is False

global_plan = build_targeted_repair_plan([
    {'kind':'blur','severity':'high','scope':'global'},
])
assert global_plan['strategy'] == 'regenerate_candidate'
assert len(global_plan['global_retry_reasons']) == 1

status = semantic_detector_status({})
assert status['configured'] is False and status['ready'] is False
root = Path(tempfile.mkdtemp())
detector = root/'detector'; detector.mkdir()
ready = semantic_detector_status({
    'ZOEIMAGEGEN_SEMANTIC_DEFECT_DETECTOR_PATH': str(detector),
    'ZOEIMAGEGEN_SEMANTIC_DEFECT_CAPABILITIES': 'face,hand,text',
})
assert ready['ready'] is True
assert ready['capabilities'] == ['face','hand','text']

print(json.dumps({
    'v080_local_quality_scoring':'pass',
    'v080_low_quality_defects_flagged':'pass',
    'v080_reference_rejection':'pass',
    'v080_quality_adjusted_reference_strength':'pass',
    'v080_targeted_repair_planner':'pass',
    'v080_global_retry_planner':'pass',
    'v080_semantic_detector_fail_closed':'pass'
}, indent=2))
