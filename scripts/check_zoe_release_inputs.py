"""Offline pre-integration gate; static checks never certify runtime integration."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import wave

FIXTURES = {
    'speech.wav': ('607c36ffa7d143cabeb6fda8aec8b37b2a7eaada0069da5d0a7ec84751f6b02b', 59929, False),
    'silence.wav': ('20eaebffe1816e0ffa6f7f854f5ef4ea80d5349faaf0ce1fec1b713e7fde58fa', 32000, True),
}


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.blocks = []
        self.current = []
        self.external = False

    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            self.active = True
            self.current = []
            self.external |= bool(dict(attrs).get('src'))

    def handle_data(self, text):
        if self.active:
            self.current.append(text)

    def handle_endtag(self, tag):
        if tag == 'script' and self.active:
            self.blocks.append(''.join(self.current))
            self.active = False


def inspect_html(path, node):
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    parser = Scripts()
    parser.feed(text)
    if parser.active or not parser.blocks or parser.external:
        raise ValueError('Incomplete or external scripts cannot be certified by this gate')
    versions = set(re.findall(r"version:\s*['\"]([0-9.]+)['\"],\s*protocol:\s*1", text))
    if len(versions) != 1:
        raise ValueError('Exactly one character-engine protocol version is required')
    for index, block in enumerate(parser.blocks):
        with tempfile.TemporaryDirectory(prefix='zoe-js-check-') as temp:
            script = Path(temp) / 'block.js'
            script.write_text(block, encoding='utf-8')
            result = subprocess.run([node, '--check', str(script)], capture_output=True, timeout=20)
            if result.returncode:
                raise ValueError('JavaScript syntax failed in block ' + str(index))
    return {'sha256': hashlib.sha256(raw).hexdigest(), 'engine_version': versions.pop(),
            'script_blocks': len(parser.blocks), 'javascript_syntax': 'passed'}


def inspect_fixtures(root):
    result = {}
    for name, (digest, frames, silent) in FIXTURES.items():
        path = root / name
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Fixture digest mismatch: ' + name)
        with wave.open(str(path), 'rb') as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getnframes()) != (1, 2, 16000, frames):
                raise ValueError('Fixture format mismatch: ' + name)
            pcm = audio.readframes(frames)
            if len(pcm) != frames * 2 or (not any(pcm)) != silent:
                raise ValueError('Fixture PCM mismatch: ' + name)
        result[name] = {'sha256': digest, 'frames': frames, 'silent': silent}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rig', type=Path, required=True)
    parser.add_argument('--wardrobe', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args(argv)
    report = {'schema': 1, 'state': 'blocked', 'checks': {}, 'blockers': [],
              'runtime_integration_verified': False, 'model_inference_verified': False,
              'production_ready': False}
    node = shutil.which('node')
    for name, path in [('rig', args.rig), ('wardrobe', args.wardrobe)]:
        try:
            if not node:
                raise ValueError('Node is unavailable')
            report['checks'][name] = inspect_html(path, node)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            report['blockers'].append(name + ': ' + str(error))
    try:
        report['checks']['fixtures'] = inspect_fixtures(args.fixtures)
    except (OSError, ValueError, wave.Error, EOFError) as error:
        report['blockers'].append('fixtures: ' + str(error))
    checks = report['checks']
    if 'rig' in checks and 'wardrobe' in checks:
        matching = checks['rig']['engine_version'] == checks['wardrobe']['engine_version']
        checks['matching_engine_versions'] = matching
        if not matching:
            report['blockers'].append('Rig and wardrobe embed different character-engine versions')
    if not report['blockers']:
        report['state'] = 'static_inputs_consistent_runtime_unverified'
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'state': report['state'], 'blockers': report['blockers']}))
    return 2 if report['blockers'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
