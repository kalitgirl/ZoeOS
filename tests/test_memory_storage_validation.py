import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoeos_integration.conversation_memory import Memory, DAY


class MemoryStorageValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.path=self.root/'conversation_memory.json'
        self.now=100*DAY

    def open(self):
        return Memory(self.root,clock=lambda:self.now)

    def reject(self,raw):
        self.path.write_bytes(raw)
        self.path.chmod(0o600)
        with self.assertRaises(ValueError):
            self.open()
        self.assertEqual(self.path.read_bytes(),raw)

    def test_non_object_and_wrong_version(self):
        for value in ([],None,{'version':True,'turns':[],'facts':[]}):
            self.reject(json.dumps(value).encode())

    def test_incomplete_rows(self):
        for turns,facts in (([{}],[]),([],[{}]),([None],[])):
            self.reject(json.dumps({'version':1,'turns':turns,'facts':facts}).encode())

    def test_duplicate_json_keys(self):
        self.reject(b'{"version":1,"version":1,"turns":[],"facts":[]}')

    def test_nonfinite_values(self):
        self.reject(b'{"version":1,"turns":[],"facts":[],"extra":NaN}')

    def test_numeric_and_nesting_limits(self):
        memory=self.open()
        memory.record('Hello','Hi')
        state=json.loads(self.path.read_bytes())
        state['turns'][0]['at']=10**400
        self.reject(json.dumps(state).encode())
        self.reject(b'['*2000+b'0'+b']'*2000)

    def test_duplicate_record_ids(self):
        memory=self.open()
        memory.record('Hello','Hi')
        state=json.loads(self.path.read_bytes())
        state['turns'].append(state['turns'][0])
        self.reject(json.dumps(state).encode())

    def test_legacy_optional_fields(self):
        memory=self.open()
        memory.record('I prefer tea.','Noted.')
        state=json.loads(self.path.read_bytes())
        state['facts'][0].pop('last_counted')
        state['facts'][0].pop('salience')
        self.path.write_text(json.dumps(state))
        self.assertEqual(self.open().inventory()['facts'][0]['text'],'I prefer tea.')

    def test_malformed_goal_graph_preserved(self):
        memory=self.open()
        memory.goal_command('/goal add rig 5 - Validate rig')
        state=json.loads(self.path.read_bytes())
        state['goals']['rig']['dependencies']=['rig']
        self.reject(json.dumps(state).encode())

    def test_oversized_write_rolls_back(self):
        memory=self.open()
        memory.record('Hello','Hi')
        before=self.path.read_bytes()
        state=memory.inventory()
        with patch('zoeos_integration.conversation_memory.MAX_FILE_BYTES',len(before)):
            with self.assertRaisesRegex(ValueError,'memory_file_limit_exceeded'):
                memory.record('A new message','A new answer')
        self.assertEqual(memory.inventory(),state)
        self.assertEqual(self.path.read_bytes(),before)


if __name__=='__main__': unittest.main()
