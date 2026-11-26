import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from zoeos_integration.conversation_history import merge_history

NOW=200000
TTL=86400


def msg(role, text, at, attachments=None):
    return SimpleNamespace(role=role,content=text,at=datetime.fromtimestamp(at,timezone.utc).isoformat(),attachments=attachments or [])


def turn(key, at, user='hello', assistant='hi'):
    return dict(id=key,at=at,expires=at+TTL,user=user,assistant=assistant)


class HistoryMergeTests(unittest.TestCase):
    def merge(self, live=(), saved=(), limit=22):
        return merge_history(list(live),list(saved),now=NOW,ttl=TTL,limit=limit)

    def texts(self, live=(), saved=(), limit=22):
        return [m['content'] for m in self.merge(live,saved,limit)]

    def test_interleaves_saved_voice_and_live_text(self):
        live=[msg('user','first',NOW-30),msg('zoe','answer',NOW-29),msg('user','last',NOW-3)]
        self.assertEqual(self.texts(live,[turn('a',NOW-20,'voice','spoken')]),['first','answer','voice','spoken','last'])

    def test_exact_pair_copy_deduplicates(self):
        live=[msg('user','hello',NOW-20),msg('zoe','hi',NOW-10)]
        self.assertEqual(self.texts(live,[turn('a',NOW-9)]),['hello','hi'])

    def test_repeated_pairs_one_to_one(self):
        live=[msg('user','hello',NOW-20),msg('assistant','hi',NOW-10)]
        self.assertEqual(self.texts(live,[turn('a',NOW-10),turn('b',NOW-9)]),['hello','hi','hello','hi'])

    def test_same_sentence_different_reply_not_suppressed(self):
        live=[msg('user','hello',NOW-20),msg('zoe','other',NOW-10)]
        self.assertEqual(self.texts(live,[turn('a',NOW-9)]),['hello','other','hello','hi'])

    def test_old_repetition_preserved(self):
        live=[msg('user','hello',NOW-50),msg('zoe','hi',NOW-49)]
        self.assertEqual(self.texts(live,[turn('a',NOW-10)]),['hello','hi','hello','hi'])

    def test_expired_future_malformed(self):
        bad=msg('user','bad',NOW); bad.at='bad'
        live=[msg('user','expired',NOW-TTL),msg('user','future',NOW+1),bad,msg('user','valid',NOW-1)]
        self.assertEqual(self.texts(live,[turn('a',NOW-TTL),turn('b',NOW+1),dict(turn('c',NOW-1),expires=NOW)]),['valid'])

    def test_dropped_message_does_not_bridge_pair(self):
        bad=msg('user','bad',NOW); bad.at='bad'
        live=[msg('user','hello',NOW-10),bad,msg('zoe','hi',NOW-9)]
        self.assertEqual(self.texts(live,[turn('a',NOW-8)]),['hello','hi','hello','hi'])

    def test_attachment_rejected(self):
        with self.assertRaises(ValueError): self.merge([msg('user','private',NOW,[{'id':'a'}])])

    def test_bounds_and_stable_ties(self):
        saved=[turn(str(i),NOW-1,str(i),'reply') for i in range(30)]
        self.assertEqual(self.texts(saved=saved,limit=4),['28','reply','29','reply'])
        with self.assertRaises(ValueError): self.merge(limit=24)

    def test_id_replay_and_roles(self):
        a=turn('a',NOW-1)
        self.assertEqual(self.merge(saved=[a,a]),[{'role':'user','content':'hello'},{'role':'assistant','content':'hi'}])


if __name__=='__main__': unittest.main()
