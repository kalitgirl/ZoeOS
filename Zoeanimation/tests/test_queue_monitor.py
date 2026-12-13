import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from Zoeanimation.queue_monitor import snapshot_queue
from Zoeanimation.monitor_cli import main
from contextlib import redirect_stdout
from io import StringIO


class QueueMonitorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.db = self.root / 'generation_queue.sqlite3'

    def populate(self):
        with sqlite3.connect(self.db) as db:
            db.executescript('''CREATE TABLE jobs(seq INTEGER,job_id TEXT,configuration TEXT,priority INTEGER);
                CREATE TABLE generation_claim(job_id TEXT,state TEXT,slot INTEGER);
                CREATE TABLE generation_gpu_binding(slot INTEGER,identity_json TEXT);
                CREATE TABLE gpu_batch_reservation(job_id TEXT,identity_json TEXT);
                CREATE TABLE gpu_batch_execution(job_id TEXT,state TEXT);''')
            db.executemany('INSERT INTO jobs VALUES(?,?,?,?)', [(1,'cpu',json.dumps({'backend':'cpu','precision':'fp32'}),0),
                (2,'gpu',json.dumps({'backend':'cuda','precision':'fp16'}),5)])
            db.execute('INSERT INTO gpu_batch_reservation VALUES (?,?)', ('gpu',json.dumps({'backend':'cuda','device_index':2})))
            db.execute("INSERT INTO gpu_batch_execution VALUES ('gpu','dispatching')")

    def test_missing_queue_does_not_create_database(self):
        self.assertEqual(snapshot_queue(self.root)['jobs'], [])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_projection_and_truncation(self):
        self.populate()
        before = self.db.read_bytes()
        snapshot = snapshot_queue(self.root, limit=1)
        self.assertTrue(snapshot['truncated'])
        self.assertEqual(snapshot['jobs'][0]['gpu_index'], 2)
        self.assertEqual(snapshot['jobs'][0]['batch_state'], 'dispatching')
        self.assertEqual(snapshot['jobs'][0]['precision'], 'fp16')
        self.assertEqual(snapshot['jobs'][0]['status'], 'not_started')
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(len(snapshot_queue(self.root)['jobs']), 2)

    def test_cli_queue_contract(self):
        self.populate()
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(['--journal-root',str(self.root),'--queue']), 0)
        data = json.loads(output.getvalue())
        self.assertEqual(data['scope'], 'read_only_queue_monitor')
        self.assertEqual([j['job_id'] for j in data['jobs']], ['gpu','cpu'])

    def test_symlink_refused(self):
        self.db.symlink_to(self.root / 'missing')
        with self.assertRaises(ValueError):
            snapshot_queue(self.root)
