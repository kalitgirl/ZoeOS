"""Exercise actual main body without importing heavyweight server globals."""
import argparse
import ast
import os
from pathlib import Path
import signal
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class ServerBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.runtime = SimpleNamespace(_lock=threading.RLock())
        self.studio = Mock()
        self.studio.close.side_effect = lambda: self.calls.append('studio')
        self.http = Mock(server_port=8765)
        self.http.server_close.side_effect = lambda: self.calls.append('http')
        self.animation = Mock()
        self.animation.close.side_effect = lambda: self.calls.append('animation')
        self.evolution = Mock()
        self.evolution.close.side_effect = lambda: self.calls.append('evolution')
        self.create = Mock(return_value=(object(), self.studio))
        self.bind = Mock(return_value=self.http)
        source = Path(__file__).resolve().parents[1] / 'zoeos_ui' / 'server.py'
        tree = ast.parse(source.read_text(encoding='utf-8'))
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main')
        namespace = dict(argparse=argparse, os=os, signal=signal, threading=threading,
            VERSION='test', RUNTIME=self.runtime, ZoeHandler=object(), VOICEGEN=object(),
            OWNER_SESSION=SimpleNamespace(token='fixture'), print=Mock(),
            create_voice_studio_handler=self.create, ThreadingHTTPServer=self.bind,
            ANIMATION_BACKEND=self.animation, EVOLUTION_CI=self.evolution)
        exec(compile(ast.Module(body=[main], type_ignores=[]), str(source), 'exec'), namespace)
        self.main = namespace['main']
        original = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, original)
        def unexpected_sigterm(_signum, _frame):
            raise AssertionError('server did not install its SIGTERM handler')
        self.previous = unexpected_sigterm
        signal.signal(signal.SIGTERM, self.previous)

    def check_cleanup(self, expected):
        self.assertEqual(self.calls, expected)
        self.assertTrue(self.runtime._research_asr_shutdown)
        self.assertEqual(signal.getsignal(signal.SIGTERM), self.previous)

    def test_normal_exit(self):
        self.main([])
        self.check_cleanup(['animation', 'evolution', 'http', 'studio'])

    def test_studio_factory_failure(self):
        self.create.side_effect = RuntimeError('factory')
        with self.assertRaisesRegex(RuntimeError, 'factory'):
            self.main([])
        self.check_cleanup(['animation', 'evolution'])

    def test_bind_failure(self):
        self.bind.side_effect = OSError('bind')
        with self.assertRaisesRegex(OSError, 'bind'):
            self.main([])
        self.check_cleanup(['animation', 'evolution', 'studio'])

    def test_evolution_start_failure(self):
        self.evolution.start.side_effect = RuntimeError('start')
        with self.assertRaisesRegex(RuntimeError, 'start'):
            self.main([])
        self.check_cleanup(['animation', 'evolution', 'http', 'studio'])
        self.http.serve_forever.assert_not_called()

    def test_real_sigterm_during_start(self):
        self.evolution.start.side_effect = lambda: os.kill(os.getpid(), signal.SIGTERM)
        self.main([])
        self.check_cleanup(['animation', 'evolution', 'http', 'studio'])
        self.http.serve_forever.assert_not_called()

    def test_real_sigterm_during_serve(self):
        self.http.serve_forever.side_effect = lambda: os.kill(os.getpid(), signal.SIGTERM)
        self.main([])
        self.check_cleanup(['animation', 'evolution', 'http', 'studio'])

    def test_cleanup_error_restores_signal(self):
        def fail():
            self.calls.append('animation')
            raise OSError('close')
        self.animation.close.side_effect = fail
        with self.assertRaisesRegex(OSError, 'close'):
            self.main([])
        self.check_cleanup(['animation', 'evolution', 'http', 'studio'])
