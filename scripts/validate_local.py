#!/usr/bin/env python3
"""Run existing ZoeOS acceptance checks locally; never install or dispatch CI."""
import json
import os
from pathlib import Path
import shutil
import shlex
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BROWSER = ROOT / 'tests/browser'
OUT = Path(tempfile.mkdtemp(prefix='zoeos-validation-'))
ENV = dict(os.environ, ZOEOS_ACCEPTANCE_PORT='8876')
for key in ('OPENAI_API_KEY', 'ZOEVOICEGEN_URL', 'ZOEVOICEGEN_COMMAND'):
    ENV[key] = ''
ENV['ZOEOS_LIVE_WEB_AVAILABLE'] = 'false'
RESULTS = []


def record(name, status, **details):
    RESULTS.append(dict(name=name, status=status, **details))
    (OUT / 'results.json').write_text(json.dumps(RESULTS, indent=2) + '\n')
    print(f'{name}: {status}', flush=True)


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def run(name, command, cwd=ROOT, timeout=900, env=None):
    log = OUT / (name + '.log')
    if not shutil.which(str(command[0])):
        record(name, 'blocked', reason='missing executable: ' + str(command[0]))
        return False
    try:
        with log.open('w') as stream:
            proc = subprocess.Popen(command, cwd=cwd, env=env or ENV,
                                    stdout=stream, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            try:
                code = proc.wait(timeout=timeout)
            finally:
                stop(proc)
        record(name, 'passed' if code == 0 else 'failed', exit_code=code, log=str(log))
        return code == 0
    except (OSError, subprocess.TimeoutExpired) as exc:
        record(name, 'failed', reason=str(exc), log=str(log))
        return False


def port_free():
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(('127.0.0.1', 8876))
            return True
        except OSError:
            return False


def browser_config(config, name):
    """Preserve suite settings while giving each run its own evidence paths."""
    artifacts = OUT / name
    artifacts.mkdir()
    wrapper = artifacts / 'playwright.config.cjs'
    base = json.dumps(str(BROWSER / config))
    dest = json.dumps(str(artifacts))
    command = json.dumps(shlex.join([sys.executable, 'tests/browser/serve.py']))
    wrapper.write_text(
        "const path = require('node:path');\n"
        f"const base = require({base});\n"
        f"const artifacts = {dest};\n"
        "module.exports = {...base,\n"
        "  outputDir: path.join(artifacts, 'results'),\n"
        "  reporter: base.reporter.map(entry => {\n"
        "    if (entry[0] === 'html') return ['html', {...entry[1], outputFolder: path.join(artifacts, 'report')}];\n"
        "    if (entry[0] === 'json') return ['json', {...entry[1], outputFile: path.join(artifacts, 'results.json')}];\n"
        "    return entry;\n"
        "  }),\n"
        f"  webServer: {{...base.webServer, command: {command}}},\n"
        "};\n"
    )
    return wrapper


def browser_checks():
    cli = BROWSER / 'node_modules/.bin/playwright'
    names = ['painted-avatar', 'chat-attachments', 'animation-setup', 'primary-artwork', 'rendered-sole']
    if not cli.is_file() or not port_free():
        for name in names:
            record(name, 'blocked', reason='Playwright dependencies missing or port 8876 occupied')
        return
    for name, config in zip(names[:3], ['playwright.config.cjs', 'chat-attachments.config.cjs', 'animation-setup.config.cjs']):
        if port_free():
            run(name, [str(cli), 'test', '--config', str(browser_config(config, name))], BROWSER, 1200)
        else:
            record(name, 'blocked', reason='port 8876 occupied')
    if not port_free():
        for name in names[3:]:
            record(name, 'blocked', reason='port 8876 occupied')
        return
    with (OUT / 'server.log').open('w') as log:
        server = subprocess.Popen([sys.executable, 'tests/browser/serve.py'], cwd=ROOT,
                                  env=ENV, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            ready = False
            for _ in range(100):
                if server.poll() is not None:
                    break
                try:
                    with opener.open('http://127.0.0.1:8876/api/health', timeout=1) as response:
                        body = json.load(response)
                        ready = response.status == 200 and body.get('ok') is True and body.get('service') == 'zoeos-ui'
                    if ready:
                        break
                except (OSError, ValueError):
                    pass
                time.sleep(.2)
            for name, script in zip(names[3:], ['zoe-v510-primary.browser.cjs', 'zoe-v510-visible-sole.browser.cjs']):
                if ready and server.poll() is None:
                    run(name, ['node', str(BROWSER / script)], env=dict(ENV, ZOE_SOLE_REPORT_DIR=str(OUT / 'sole-pixels')))
                else:
                    record(name, 'blocked', reason='isolated acceptance server not healthy')
        finally:
            stop(server)


def native_checks():
    boot = OUT / 'native-bootstrap'
    if run('swift-compile', ['swiftc', 'macOS/ZoeOS/ZoeOS/NativeBackendProtocol.swift', 'tests/native_bootstrap.swift', '-o', str(boot)]):
        run('swift-bootstrap', [str(boot)])
    else:
        record('swift-bootstrap', 'blocked', reason='bootstrap compilation did not pass')
    run('rig-host-syntax', ['node', '--check', 'macOS/ZoeOS/ZoeOS/ZoeRig/zoe-rig-host-link.js'])
    run('rig-state-syntax', ['node', '--check', 'macOS/ZoeOS/ZoeOS/ZoeRig/zoe-rig-character-state.js'])
    run('rig-host', ['node', '--test', 'tests/zoe_rig_host_link.test.cjs'])
    run('rig-manifest', ['node', 'scripts/verify-zoe-rig-assets.cjs'])
    run('rig-asset-tests', ['node', '--test', 'tests/zoe_rig_asset_integrity.test.cjs'])
    derived = OUT / 'DerivedData'
    if run('xcode-build', ['xcodebuild', '-project', 'macOS/ZoeOS/ZoeOS.xcodeproj', '-scheme', 'ZoeOS', '-configuration', 'Debug', '-destination', 'platform=macOS', '-derivedDataPath', str(derived), 'CODE_SIGNING_ALLOWED=NO', 'build']):
        source = ROOT / 'macOS/ZoeOS/ZoeOS/ZoeRig'
        target = derived / 'Build/Products/Debug/ZoeOS.app/Contents/Resources/ZoeRig'
        paths = ['Zoe_Rig_v12.93.html', 'zoe-rig-host-link.js', 'manifest.json', 'zoe-rig-character-state.js', 'Candidates/Zoe_Rig_v13.42_Consolidated.html', 'Candidates/Zoe_Rig_v13.4_UpperBody.html', 'Candidates/ZoeStyles_Review.html', 'Candidates/Zoe_Rig_Combined_Surface_Candidate.html']
        for path in paths:
            run('bundle-' + Path(path).stem, ['cmp', str(source / path), str(target / path)])
    else:
        record('xcode-resources', 'blocked', reason='Xcode build did not pass')


def checkout_provenance():
    """Reject an unidentifiable checkout; record dirty trees without hiding them."""
    log = OUT / 'checkout.txt'
    commands = [['git', 'rev-parse', '--show-toplevel'], ['git', 'rev-parse', 'HEAD'],
                ['git', 'status', '--porcelain']]
    values = []
    try:
        with log.open('w') as stream:
            for args in commands:
                result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=10)
                stream.write(result.stdout + result.stderr)
                if result.returncode != 0:
                    record('checkout', 'blocked', reason='git provenance unavailable', log=str(log))
                    return False
                values.append(result.stdout.strip())
        if Path(values[0]).resolve() != ROOT.resolve() or not values[1]:
            record('checkout', 'blocked', reason='not the ZoeOS repository root', log=str(log))
            return False
    except (OSError, subprocess.TimeoutExpired) as exc:
        record('checkout', 'blocked', reason=str(exc), log=str(log))
        return False
    record('checkout', 'passed', commit=values[1], dirty=bool(values[2]), log=str(log))
    return True


def main():
    print('Evidence:', OUT, flush=True)
    if not (ROOT / 'tests/browser/serve.py').is_file():
        record('checkout', 'blocked', reason='run from a complete ZoeOS checkout')
        return 2
    try:
        if not checkout_provenance():
            return 2
        browser_checks()
        native_checks()
    except (OSError, subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        record('runner', 'failed', reason=str(exc) or 'interrupted')
    return 1 if any(r['status'] == 'failed' for r in RESULTS) else 2 if any(r['status'] == 'blocked' for r in RESULTS) else 0


if __name__ == '__main__':
    sys.exit(main())
