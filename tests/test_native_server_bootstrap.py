"""Exercise the actual port-zero launcher and private cookie bootstrap locally."""
import http.cookiejar
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


class NativeServerBootstrapTests(unittest.TestCase):
    def test_native_parent_lease_eof_gracefully_stops_the_server(self):
        with tempfile.TemporaryDirectory() as scratch:
            env = dict(os.environ, PYTHONUNBUFFERED='1', OPENAI_API_KEY='',
                       ZOEOS_EXECUTION_LEDGER=str(Path(scratch) / 'ledger.jsonl'))
            process = subprocess.Popen([sys.executable, 'run_zoeos.py', '--port', '0', '--parent-lease'],
                                       cwd=ROOT, env=env, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    pending, ready = b'', False
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline and not ready:
                        for key, _ in selector.select(.2):
                            chunk = os.read(key.fd, 8192)
                            if not chunk:
                                self.fail('Server exited before native lease bootstrap (output withheld)')
                            pending += chunk
                            ready = b'ZoeCode owner session: ' in pending and pending.endswith(b'\n')
                            self.assertLess(len(pending), 8192, 'Bootstrap output bound')
                self.assertTrue(ready, 'No native lease bootstrap received')
                self.assertIsNone(process.poll())
                # Simulate the app process disappearing without sending a signal.
                process.stdin.close()
                self.assertEqual(process.wait(timeout=10), 0)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                process.stdin.close()
                process.stdout.close()

    def test_private_port_owner_cookie_and_protected_route(self):
        with tempfile.TemporaryDirectory() as scratch:
            env = dict(os.environ, PYTHONUNBUFFERED='1', OPENAI_API_KEY='',
                       ZOEVOICEGEN_URL='', ZOEVOICEGEN_COMMAND='', ZOEOS_LIVE_WEB_AVAILABLE='false',
                       ZOEOS_EXECUTION_LEDGER=str(Path(scratch) / 'ledger.jsonl'))
            process = subprocess.Popen([sys.executable, 'run_zoeos.py', '--port', '0'],
                                       cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    pending, launch = b'', None
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline and launch is None:
                        for key, _ in selector.select(.2):
                            chunk = os.read(key.fd, 8192)
                            if not chunk:
                                self.fail('Backend exited before session bootstrap (output withheld)')
                            pending += chunk
                            while b'\n' in pending:
                                line, pending = pending.split(b'\n', 1)
                                prefix = b'ZoeCode owner session: '
                                if line.startswith(prefix):
                                    launch = line[len(prefix):].decode('ascii')
                            self.assertLess(len(pending), 8192, 'Bootstrap line bound')
                self.assertTrue(launch is not None, 'No private launch URL received')
                parts = urlsplit(launch)
                self.assertTrue(parts.hostname == '127.0.0.1' and 0 < parts.port < 65536)
                base = f'http://127.0.0.1:{parts.port}'
                health = json.load(urllib.request.urlopen(base + '/api/health', timeout=5))
                self.assertEqual(health['service'], 'zoeos-ui')
                self.assertTrue(health['ok'])
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    urllib.request.urlopen(base + '/api/surfacecorrect/health', timeout=5)
                self.assertEqual(denied.exception.code, 401)
                denied.exception.close()
                jar = http.cookiejar.CookieJar()
                client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
                with client.open(launch, timeout=5) as response:
                    self.assertTrue(response.geturl() == base + '/')
                self.assertTrue(any(cookie.name == 'zoeos_owner' for cookie in jar))
                with client.open(base + '/api/surfacecorrect/health', timeout=5) as response:
                    self.assertEqual(response.status, 200)
                # Never emit the URL, cookie value or child stdout, including on failure.
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                process.stdout.close()
