import hashlib
import unittest
from zoeos_integration.research_source_review import review, DAY, source_url, recommend_checks
from zoeos_integration.evidence_gaps import inspect

NOW=100*DAY


def row(url='https://example.org/release', stance='supports', at=NOW, excerpt='Supplied text'):
    return dict(claim_id='release',url=url,observed_at=at,excerpt=excerpt,stance=stance)


class ResearchTests(unittest.TestCase):
    def test_empty_is_not_verification(self):
        result=review([],now=NOW)
        self.assertEqual(result['claims'],[])
        for k in ('source_content_retrieved','source_independence_verified','factual_accuracy_verified','execution_authorized'):
            self.assertFalse(result[k])

    def test_conflict_is_retained(self):
        result=review([row(),row('https://other.example/release','contradicts')],now=NOW)
        self.assertEqual(result['claims'][0]['state'],'conflicting_supplied_evidence')
        self.assertEqual(len(result['claims'][0]['sources']),2)

    def test_same_host_does_not_imply_multiple_sources(self):
        result=review([row(),row('https://example.org/another')],now=NOW)
        self.assertEqual(result['claims'][0]['state'],'single_host_evidence')
        self.assertEqual(result['claims'][0]['distinct_hosts'],1)

    def test_multiple_hosts_not_independent(self):
        result=review([row(),row('https://other.example/release')],now=NOW)
        self.assertEqual(result['claims'][0]['state'],'multiple_host_evidence')
        self.assertFalse(result['source_independence_verified'])

    def test_canonical_duplicate_and_digest(self):
        records=[row(),row('https://EXAMPLE.org:443/release#part')]
        result=review(records,now=NOW)
        sources=result['claims'][0]['sources']
        self.assertEqual(len(sources),1)
        self.assertEqual(sources[0]['excerpt_sha256'],hashlib.sha256(b'Supplied text').hexdigest())
        self.assertNotIn('Supplied text',str(result))
        self.assertEqual(len(records),2)

    def test_same_url_conflicting_annotations_not_erased(self):
        result=review([row(),row(stance='contradicts')],now=NOW)
        self.assertEqual(result['claims'][0]['state'],'conflicting_supplied_evidence')

    def test_older_observation_boundary(self):
        self.assertEqual(review([row(at=NOW-30*DAY)],now=NOW)['claims'][0]['state'],'older_observations_only')
        self.assertEqual(review([row(at=NOW-30*DAY+1)],now=NOW)['claims'][0]['state'],'single_host_evidence')

    def test_invalid_urls(self):
        for value in ('file:///tmp/a','https://user:pass@example.org','https://example.org:bad','https://example.org/a\n','https://localhost'):
            with self.assertRaises(ValueError): source_url(value)

    def test_invalid_and_bounded_records(self):
        for records in ([row(at=NOW+1)],[row(at=True)],[row(at=float('nan'))],[row(stance='verified')],[row(excerpt='x'*2001)],[row()]*65,[dict(row(),verified=True)]):
            with self.assertRaises(ValueError): review(records,now=NOW)
        for now in (True, -1, float('inf'), 10**400):
            with self.assertRaises(ValueError): review([],now=now)

    def test_rc26_recommends_specific_checks(self):
        r=inspect('Latest release',now=NOW)
        self.assertEqual(r['recommended_checks'],recommend_checks(['current_source_missing']))
        self.assertFalse(r['current_source_verified'])
        self.assertEqual(inspect('Explain a rig',now=NOW)['recommended_checks'],[])


if __name__=='__main__': unittest.main()
