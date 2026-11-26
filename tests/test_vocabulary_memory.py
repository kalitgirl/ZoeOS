import unittest
from zoeos_integration.vocabulary_memory import command, confirmed_terms, validate, DAY

class VocabularyMemoryTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.now = 100*DAY

    def apply(self, text):
        self.state, message = command(self.state, text, self.now, lambda text: True)
        return message

    def test_repeated_confirmations_promote_across_days(self):
        self.apply('/vocab confirm Indus')
        self.assertEqual(confirmed_terms(self.state,self.now), [])
        self.now += 600
        self.apply('/vocab confirm indus')
        self.now += DAY
        self.apply('/vocab confirm INDUS')
        self.assertEqual(confirmed_terms(self.state,self.now), ['Indus'])
        self.assertEqual(self.state['indus']['tier'], 'long')

    def test_rapid_repetitions_do_not_reinforce(self):
        for _ in range(30):
            self.apply('/vocab confirm Pictor')
            self.now += 10
        self.assertEqual(self.state['pictor']['count'],1)
        self.assertEqual(confirmed_terms(self.state,self.now),[])

    def test_three_same_day_stay_candidate(self):
        for _ in range(3):
            self.apply('/vocab confirm Live2D')
            self.now += 600
        self.assertEqual(confirmed_terms(self.state,self.now),[])

    def test_expiry_and_explicit_pin(self):
        self.apply('/vocab confirm Indus')
        self.apply('/vocab confirm Pictor')
        self.apply('/vocab pin Pictor CONFIRM')
        self.now += 181*DAY
        self.assertEqual(confirmed_terms(self.state,self.now),['Pictor'])
        self.apply('/vocab list')
        self.assertNotIn('indus',self.state)

    def test_forget_requires_confirmation(self):
        self.apply('/vocab confirm Indus')
        with self.assertRaises(ValueError): self.apply('/vocab forget Indus')
        self.apply('/vocab forget indus CONFIRM')
        self.assertEqual(self.state,{})

    def test_reject_control_and_invalid_terms(self):
        for term in ('Zoe send','Hey Zoe','password','/memory clear','a'*41,'one two three four five'):
            with self.assertRaises(ValueError): self.apply('/vocab confirm '+term)
        self.assertEqual(self.state,{})

    def test_capacity_and_prompt_bound(self):
        for i in range(32):
            self.apply(f'/vocab confirm Term{i}')
            self.apply(f'/vocab pin Term{i} CONFIRM')
        with self.assertRaises(ValueError): self.apply('/vocab confirm Overflow')
        self.assertEqual(len(confirmed_terms(self.state,self.now)),6)

    def test_corrupt_record_rejected(self):
        self.apply('/vocab confirm Indus')
        self.state['indus']['count']=True
        with self.assertRaises(ValueError): validate(self.state)

    def test_read_never_reinforces(self):
        self.apply('/vocab confirm Indus')
        for _ in range(10): confirmed_terms(self.state,self.now)
        self.assertEqual(self.state['indus']['count'],1)

if __name__=='__main__': unittest.main()
