import json
import hashlib
import unittest
from zoeos_integration.speaker_calibration import evaluate, CATEGORIES, SPLITS


def fixture():
    rows=[]
    for split in SPLITS:
        for category in CATEGORIES:
            for i in range(5):
                key=f'{split}-{category}-{i}'
                a,b=(.90,.2) if category=='owner' else (.85,.85)
                rows.append(dict(case_id=key,group_id=key,split=split,category=category,target_score=a,exclusion_score=b))
    return dict(schema_version=1,encoder_sha256='a'*64,target_reference_sha256='b'*64,exclusion_reference_sha256='c'*64,rows=rows)


def run(data): return evaluate(json.dumps(data).encode())


class CalibrationTests(unittest.TestCase):
    def test_clear_candidate_and_baseline(self):
        r=run(fixture())
        self.assertEqual(r['state'],'criteria_met_for_review')
        self.assertEqual(r['candidate']['threshold'],.9)
        self.assertEqual(r['candidate']['margin'],.5)
        self.assertEqual(r['candidate']['heldout']['owner']['errors'],0)
        self.assertEqual(r['grid_size'],110)

    def test_heldout_never_changes_selected_candidate(self):
        data=fixture(); before=run(data)['candidate']
        for row in data['rows']:
            if row['split']=='heldout' and row['category']=='echo':
                row.update(target_score=.95,exclusion_score=.1)
        r=run(data); self.assertEqual(r['state'],'heldout_criteria_not_met')
        self.assertEqual(r['candidate']['threshold'],before['threshold'])
        self.assertEqual(r['candidate']['margin'],before['margin'])
        self.assertEqual(r['candidate']['heldout']['echo']['errors'],5)

    def test_no_candidate(self):
        data=fixture()
        for row in data['rows']:
            if row['category']=='other': row.update(target_score=.95,exclusion_score=.1)
        r=run(data); self.assertIsNone(r['candidate']);self.assertEqual(r['state'],'no_calibration_candidate')

    def test_split_leakage_and_duplicate_cases(self):
        data=fixture(); data['rows'][-1]['group_id']=data['rows'][0]['group_id']
        with self.assertRaises(ValueError): run(data)
        data=fixture(); data['rows'][-1]['case_id']=data['rows'][0]['case_id']
        with self.assertRaises(ValueError): run(data)

    def test_groups_not_just_row_counts(self):
        data=fixture()
        for row in data['rows'][:5]: row['group_id']='same'
        with self.assertRaises(ValueError): run(data)
        data=fixture();data['rows'].pop()
        with self.assertRaises(ValueError): run(data)

    def test_scores_strict(self):
        for bad in (True,None,float('nan'),float('inf'),1.01,-1.01,'0.9'):
            data=fixture();data['rows'][0]['target_score']=bad
            with self.assertRaises(ValueError): run(data)

    def test_invalid_context_and_duplicate_json(self):
        data=fixture();data['exclusion_reference_sha256']=data['target_reference_sha256']
        with self.assertRaises(ValueError): run(data)
        with self.assertRaises(ValueError): evaluate(b'{"schema_version":1,"schema_version":1}')

    def test_false_reject_boundary(self):
        data=fixture();data['rows'][0]['target_score']=.1
        self.assertEqual(run(data)['state'],'criteria_met_for_review')
        data['rows'][1]['target_score']=.1
        self.assertEqual(run(data)['state'],'no_calibration_candidate')

    def test_no_authority_no_raw_scores(self):
        raw=json.dumps(fixture()).encode();r=evaluate(raw)
        self.assertEqual(r['input_sha256'],hashlib.sha256(raw).hexdigest())
        for k in ('measurements_independently_verified','split_independence_verified','authentication','live_configuration_changed'):
            self.assertFalse(r[k])
        self.assertNotIn('case_id',json.dumps(r));self.assertNotIn('target_score',json.dumps(r))

    def test_negative_categories_not_pooled(self):
        data=fixture();data['rows'][5].update(target_score=.95,exclusion_score=.1)
        self.assertEqual(run(data)['state'],'no_calibration_candidate')


if __name__=='__main__': unittest.main()
