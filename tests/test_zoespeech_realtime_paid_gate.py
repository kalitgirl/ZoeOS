"""Offline cost-control checks: no credentials or real WebSocket connections."""
import os
import sys
import unittest
from unittest.mock import Mock, patch

from zoeos_integration import zoespeech_realtime as live


class PaidGateTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {
            'OPENAI_API_KEY': 'fixture-only', 'ZOEOS_CLOUD_TRANSCRIPTION': '1',
            'ZOEOS_CLOUD_LIVE': '1', 'ZOEOS_TRANSCRIPTION_PROVIDER': 'cloud',
            'ZOEOS_ALLOW_PAID_SPEECH': '1'}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        session = patch.object(live, '_SESSION', None)
        session.start()
        self.addCleanup(session.stop)
        spec = patch.object(live.importlib.util, 'find_spec', return_value=object())
        spec.start()
        self.addCleanup(spec.stop)
        self.websocket = Mock()
        modules = patch.dict(sys.modules, {'websocket': self.websocket})
        modules.start()
        self.addCleanup(modules.stop)

    def assert_blocked(self):
        self.assertFalse(live.configured())
        with self.assertRaises(live.TranscriptionError) as caught:
            live.action('start', {})
        self.assertEqual(caught.exception.status, 503)
        self.websocket.create_connection.assert_not_called()

    def test_default_local(self):
        os.environ.pop('ZOEOS_TRANSCRIPTION_PROVIDER')
        self.assert_blocked()

    def test_paid_permission_must_be_explicit(self):
        for value in ('', '0', 'true'):
            os.environ['ZOEOS_ALLOW_PAID_SPEECH'] = value
            self.assert_blocked()
        os.environ.pop('ZOEOS_ALLOW_PAID_SPEECH')
        self.assert_blocked()

    def test_all_opt_ins_required(self):
        self.assertTrue(live.configured())
        for key in ('ZOEOS_CLOUD_TRANSCRIPTION', 'ZOEOS_CLOUD_LIVE', 'OPENAI_API_KEY'):
            value = os.environ.pop(key)
            self.assert_blocked()
            os.environ[key] = value

    def active_session(self):
        session = live.Session(Mock())
        session.ready = True
        live._SESSION = session
        self.addCleanup(session.close)
        return session

    def test_revocation_blocks_append_and_commit(self):
        os.environ.pop('ZOEOS_ALLOW_PAID_SPEECH')
        for op in ('append', 'commit'):
            session = self.active_session()
            with self.assertRaises(live.TranscriptionError) as caught:
                live.action(op, {'session_id': session.id})
            self.assertEqual(caught.exception.status, 503)
            self.assertTrue(session.closed)
            session.socket.send.assert_not_called()

    def test_revocation_closes_session_on_poll(self):
        session = self.active_session()
        os.environ.pop('ZOEOS_ALLOW_PAID_SPEECH')
        result = live.action('poll', {'session_id': session.id})
        self.assertTrue(result['closed'])
        self.assertEqual(result['error'], 'cloud_live_not_configured')
        session.socket.send.assert_not_called()

    def test_cancel_allowed_without_paid_permission(self):
        session = self.active_session()
        os.environ.pop('ZOEOS_ALLOW_PAID_SPEECH')
        self.assertTrue(live.action('cancel', {'session_id': session.id})['closed'])
        session.socket.send.assert_not_called()
