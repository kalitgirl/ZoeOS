import unittest
from copy import deepcopy
from skills.evolution.safe_evolution_proposal_engine import SafeEvolutionProposalEngine, EvolutionProposalError
from skills.evolution.strategy_comparison import compare_strategies


def candidate(cid, benefit, risk, confidence=.8, testability=.8, reversibility=.8):
    return dict(candidate_id=cid,title=cid,summary="Test strategy",
                benefit=benefit,risk=risk,confidence=confidence,
                testability=testability,reversibility=reversibility,
                required_tests=["regression"],rollback_plan="Revert isolated change.",
                touches_invariants=[])


def proposal(*rows):
    return SafeEvolutionProposalEngine().propose([],list(rows),component_version="test")


class StrategyTests(unittest.TestCase):
    def test_dominated_candidate(self):
        p=proposal(candidate("a",.8,.1),candidate("b",.4,.4))
        r=compare_strategies(p)
        self.assertTrue(r["selection_stable"])
        b=next(x for x in r["alternatives"] if x["candidate_id"]=="b")
        self.assertEqual(b["dominated_by"],["a"])

    def test_tradeoff_changes_preference(self):
        p=proposal(candidate("big",1,.5),candidate("small",.4,.05))
        r=compare_strategies(p)
        self.assertFalse(r["selection_stable"])
        self.assertEqual(r["profiles"]["benefit_first"]["preferred"],"big")
        self.assertEqual(r["profiles"]["risk_first"]["preferred"],"small")

    def test_original_proposal_unchanged(self):
        p=proposal(candidate("a",.7,.1))
        before=deepcopy(p)
        r=compare_strategies(p)
        self.assertEqual(p,before)
        self.assertEqual(r["source_fingerprint"],p["evolution_proposal_fingerprint"])
        self.assertFalse(r["execution_authorized"])
        self.assertTrue(r["approval_required"])
        self.assertEqual(r["profiles"]["balanced"]["scores"][0]["score"],p["selected_candidate"]["score"])

    def test_tampered_source_rejected(self):
        p=proposal(candidate("a",.7,.1))
        p["ranked_candidates"][0]["risk"]=0
        with self.assertRaises(EvolutionProposalError):
            compare_strategies(p)

    def test_legacy_and_malformed_rejected(self):
        for p in (None,{},{"schema_version":1}):
            with self.assertRaises(EvolutionProposalError):
                compare_strategies(p)

    def test_equal_candidates_not_dominated(self):
        p=proposal(candidate("a",.7,.1),candidate("b",.7,.1))
        r=compare_strategies(p)
        self.assertTrue(all(not x["dominated_by"] for x in r["alternatives"]))
        self.assertEqual(compare_strategies(p),r)

    def test_validation_priority(self):
        p=proposal(candidate("a",.9,.1,testability=.2),candidate("b",.5,.1,testability=1))
        r=compare_strategies(p)
        self.assertEqual(r["profiles"]["validation_first"]["preferred"],"b")


if __name__=="__main__":
    unittest.main()
