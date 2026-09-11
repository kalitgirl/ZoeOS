"""Restored bundled source must never turn a failed probe into ready TTS."""
from pathlib import Path
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skills.voicegen.module_runner import ZoeVoiceGenRunner, SUPPORTED_OPERATIONS


class BundledReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.backend = root / 'backend.py'
        self.backend.write_text('raise SystemExit(2)\n')
        with patch.dict(os.environ, {'ZOEVOICEGEN_URL': '', 'ZOEVOICEGEN_COMMAND': ''}), patch.object(ZoeVoiceGenRunner, '_resolve_bundled_module', return_value=None):
            self.runner = ZoeVoiceGenRunner(root / 'runtime')
        self.runner.command = f'{shlex.quote(sys.executable)} {shlex.quote(str(self.backend))}'
        self.runner.bundled_backend = str(self.backend)
        self.runner.bundled_module_version = '1.3'

    def tearDown(self):
        self.temp.cleanup()

    def report(self, **changes):
        value = {'ok': True, 'version': '1.3.0', 'operations': {op: {'ready': op == 'voice_isolation'} for op in SUPPORTED_OPERATIONS}}
        value.update(changes)
        return value

    def assert_probe_blocked(self, raw='{}', code=0, exception=None):
        result = subprocess.CompletedProcess([], code, stdout=raw, stderr='')
        with patch('skills.voicegen.module_runner.subprocess.run', return_value=result, side_effect=exception):
            health = self.runner.health()
            self.assertIs(health['ok'], False)
            self.assertEqual(health['error'], 'voicegen_command_health_unavailable')
            for op in SUPPORTED_OPERATIONS:
                self.assertIs(health['operations'][op]['ready'], False)
                self.assertFalse(self.runner.operation_ready(op))
            with self.assertRaisesRegex(RuntimeError, 'voicegen_operation_not_ready:native_tts'):
                self.runner.synthesize('Do not fabricate voice output.')

    def test_real_failed_probe_is_blocked(self):
        self.assertFalse(self.runner.health()['ok'])
        self.assertFalse(self.runner.operation_ready('native_tts'))

    def test_nonzero_exit_is_blocked_even_with_valid_json(self):
        self.assert_probe_blocked(json.dumps(self.report()), code=2)

    def test_timeout_is_blocked(self):
        self.assert_probe_blocked(exception=subprocess.TimeoutExpired('backend', 20))

    def test_empty_object_is_blocked(self):
        self.assert_probe_blocked('{}')

    def test_malformed_json_is_blocked(self):
        self.assert_probe_blocked('not JSON')

    def test_array_is_blocked(self):
        self.assert_probe_blocked('[]')

    def test_missing_operation_is_blocked(self):
        report = self.report()
        report['operations'].pop('native_tts')
        self.assert_probe_blocked(json.dumps(report))

    def test_non_boolean_ready_is_blocked(self):
        report = self.report()
        report['operations']['native_tts']['ready'] = 'false'
        self.assert_probe_blocked(json.dumps(report))

    def test_non_boolean_ok_is_blocked(self):
        self.assert_probe_blocked(json.dumps(self.report(ok='true')))

    def test_valid_probe_preserves_per_operation_readiness(self):
        result = subprocess.CompletedProcess([], 0, stdout=json.dumps(self.report()), stderr='')
        with patch('skills.voicegen.module_runner.subprocess.run', return_value=result):
            self.assertTrue(self.runner.health()['ok'])
            self.assertTrue(self.runner.operation_ready('voice_isolation'))
            self.assertFalse(self.runner.operation_ready('native_tts'))

    def test_explicit_failed_health_is_blocked(self):
        result = subprocess.CompletedProcess([], 0, stdout=json.dumps(self.report(ok=False)), stderr='')
        with patch('skills.voicegen.module_runner.subprocess.run', return_value=result):
            self.assertFalse(self.runner.health()['ok'])
            self.assertFalse(self.runner.operation_ready('voice_isolation'))

    def test_missing_operation_never_inherits_legacy_tts_fallback(self):
        with patch.object(self.runner, 'health', return_value={'ok': True, 'operations': {}}):
            self.assertFalse(self.runner.operation_ready('native_tts'))

    def test_explicit_legacy_command_compatibility_preserved(self):
        self.runner.bundled_backend = None
        with patch.object(self.runner, '_command_health', return_value=None):
            self.assertTrue(self.runner.health()['ok'])
            self.assertTrue(self.runner.operation_ready('native_tts'))


if __name__ == '__main__':
    unittest.main()
