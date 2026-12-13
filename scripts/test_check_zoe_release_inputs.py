import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('gate', Path(__file__).with_name('check_zoe_release_inputs.py'))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class GateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.node = shutil.which('node')
        if not self.node:
            self.skipTest('Node unavailable')

    def page(self, text):
        path = self.root / 'input.html'
        path.write_text(text)
        return path

    def test_valid_script_and_version(self):
        result = gate.inspect_html(self.page("<script>const e={version:'13.57.00',protocol:1};</script>"), self.node)
        self.assertEqual(result['engine_version'], '13.57.00')
        self.assertEqual(result['script_blocks'], 1)

    def test_syntax_failure(self):
        with self.assertRaisesRegex(ValueError, 'syntax'):
            gate.inspect_html(self.page("<script>const e={version:'13.57.00',protocol:1};const broken=;</script>"), self.node)

    def test_incomplete_or_external_scripts(self):
        for text in ("<script src='remote.js'></script>", '<script>const x=1;', '<html></html>'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                gate.inspect_html(self.page(text), self.node)

    def test_ambiguous_version_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Exactly one'):
            gate.inspect_html(self.page("<script>const a={version:'1',protocol:1},b={version:'2',protocol:1};</script>"), self.node)

    def test_corrupt_fixture_rejected(self):
        (self.root / 'speech.wav').write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError, 'digest'):
            gate.inspect_fixtures(self.root)


if __name__ == '__main__':
    unittest.main()
