"""Exercise real local HTTP startup, adoption, cancellation and owned process groups."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from Zoeanimation.backend_manager import BackendManager


SERVER = '''import argparse,json,os,subprocess,sys,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
root=Path(__file__).parent
p=argparse.ArgumentParser()
p.add_argument('--listen');p.add_argument('--port',type=int);p.add_argument('--disable-auto-launch',action='store_true');p.add_argument('--cpu',action='store_true')
a=p.parse_args()
(root/'args.json').write_text(json.dumps(sys.argv[1:]))
childcode="import signal,time,sys;signal.signal(signal.SIGTERM,signal.SIG_IGN);open(sys.argv[1],'w').write('ready');time.sleep(120)"
child=subprocess.Popen([sys.executable,'-c',childcode,str(root/'child.ready')])
(root/'child.pid').write_text(str(child.pid))
def exit_when_requested():
 while not (root/'exit-parent').exists(): time.sleep(.05)
 os._exit(0)
threading.Thread(target=exit_when_requested,daemon=True).start()
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
  self.wfile.write(json.dumps({'system':{'comfyui_version':'0.33.1'},'devices':[{'type':'cpu'}]}).encode())
 def log_message(self,*args): pass
HTTPServer(('127.0.0.1',a.port),Handler).serve_forever()
'''


@unittest.skipIf(os.name == "nt", "POSIX process-group lifecycle fixtures")
class BackendManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "project"
        registry = self.project / "Zoeanimation/config/upstreams.json"
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps({"upstreams": {"comfyui": {"recommended_version": "0.33.1"}}}))
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            self.port = port.getsockname()[1]
        self.configured = []
        self.manager = BackendManager(self.project, lambda: self.configured.append(True),
                                      port=self.port, startup_timeout=4)
        self.addCleanup(self.manager.close)
        self.backend = self.manager.managed_root

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.backend), *args], stderr=subprocess.DEVNULL, text=True)

    def make_backend(self):
        self.backend.mkdir(parents=True)
        (self.backend / "main.py").write_text(SERVER)
        (self.backend / "comfyui_version.py").write_text('__version__ = "0.33.1"\n')
        (self.backend / ".gitignore").write_text('.venv/\n')
        python = self.backend / ".venv/bin/python"
        python.parent.mkdir(parents=True)
        python.symlink_to(sys.executable)
        (self.backend / ".venv/pyvenv.cfg").write_text('include-system-site-packages = false\n')
        self.git("init", "--quiet")
        self.git("add", "main.py", "comfyui_version.py", ".gitignore")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "--quiet", "-m", "Fixture")
        self.git("tag", "v0.33.1")
        self.git("remote", "add", "origin", "https://github.com/Comfy-Org/ComfyUI.git")
        self.write_config()

    def write_config(self, **extra):
        self.manager.runtime.mkdir(parents=True, exist_ok=True)
        self.manager.config_path.write_text(json.dumps({"comfyui_root": str(self.backend), "cpu": True, **extra}))

    def wait_for(self, predicate, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(.025)
        self.fail("Timed out waiting for lifecycle condition")

    def finished(self):
        return not self.manager._busy

    @staticmethod
    def alive(pid):
        try:
            os.kill(pid, 0)
            stat = Path(f"/proc/{pid}/stat")
            return not stat.exists() or stat.read_text().split()[2] != "Z"
        except ProcessLookupError:
            return False

    def child_pid(self):
        self.wait_for(lambda: (self.backend / "child.ready").exists())
        return int((self.backend / "child.pid").read_text())

    def test_fixed_launch_ignores_saved_command_and_closes_term_ignoring_child(self):
        self.make_backend()
        marker = self.project / "injected-command"
        self.write_config(launch_command=["touch", str(marker)])
        self.assertTrue(self.manager.start()["accepted"])
        self.wait_for(self.finished)
        report = self.manager.status()
        self.assertTrue(report["running"])
        self.assertFalse(report["capability"]["generation_ready"])
        args = json.loads((self.backend / "args.json").read_text())
        self.assertIn("--cpu", args)
        self.assertEqual(args[args.index("--listen") + 1], "127.0.0.1")
        self.assertFalse(marker.exists())
        self.assertEqual(self.configured, [True])
        self.assertTrue(self.manager._config()["auto_start"])
        child = self.child_pid()
        process = self.manager._server
        self.manager.close()
        self.wait_for(lambda: not self.alive(child))
        self.assertIsNotNone(process.poll())
        self.assertIsNone(self.manager._server)

    def test_close_kills_owned_descendants_even_when_server_leader_exited(self):
        self.make_backend()
        self.manager.start()
        self.wait_for(self.finished)
        child = self.child_pid()
        (self.backend / "exit-parent").touch()
        self.wait_for(lambda: self.manager._server is None)
        self.manager.close()
        self.wait_for(lambda: not self.alive(child))

    def test_adopted_server_is_not_terminated(self):
        self.make_backend()
        external = subprocess.Popen([sys.executable, str(self.backend / "main.py"), "--port", str(self.port)],
                                    start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(BackendManager._stop, external)
        self.wait_for(lambda: self.manager._probe() is not None)
        child = self.child_pid()
        self.manager.start()
        self.wait_for(self.finished)
        self.assertIsNone(self.manager._server)
        self.manager.close()
        self.assertIsNone(external.poll())
        self.assertTrue(self.alive(child))

    def test_retry_install_repairs_existing_partial_installation(self):
        self.make_backend()
        attempts = []
        def installer(backend, cpu):
            attempts.append((backend, cpu))
            if len(attempts) == 1:
                raise RuntimeError("Interrupted dependency download")
        with patch.object(self.manager, "_install", side_effect=installer):
            self.manager.install()
            self.wait_for(self.finished)
            self.assertEqual(self.manager.status()["phase"], "failed")
            self.manager.install()
            self.wait_for(self.finished)
        self.assertEqual(len(attempts), 2)
        self.assertTrue(self.manager.status()["running"])

    def test_successful_installer_stream_reaches_eof_and_releases_guard(self):
        self.make_backend()
        package = self.project / "Zoeanimation"
        (package / "__init__.py").write_text("")
        (package / "install_comfyui.py").write_text(
            "print('Installing synthetic dependencies...', flush=True)\n"
            "print('Verified synthetic model checksums.', flush=True)\n")
        self.manager.install()
        self.wait_for(self.finished)
        self.assertEqual(self.manager.status()["task"]["status"], "completed")
        self.assertTrue(self.manager.status()["running"])
        self.assertIsNone(self.manager._installer)
        self.assertEqual(list(self.manager.runtime.glob("child-result-*.json")), [])
        self.assertIn("Verified synthetic", (self.manager.runtime / "backend-setup.log").read_text())

    def test_forced_controller_death_kills_entire_owned_session(self):
        self.make_backend()
        controller_file = self.project / "controller.py"
        actual_project = Path(__file__).resolve().parents[2]
        controller_file.write_text(
            f"import sys,time,threading\nsys.path.insert(0,{str(actual_project)!r})\n"
            "from pathlib import Path\nfrom Zoeanimation.backend_manager import BackendManager\n"
            f"m=BackendManager({str(self.project)!r},port={self.port},startup_timeout=4)\n"
            "m.start()\nwhile m._busy: time.sleep(.02)\n"
            f"Path({str(self.project / 'controller-ready')!r}).write_text(str(m._server.pid))\n"
            "threading.Event().wait()\n")
        controller = subprocess.Popen([sys.executable, str(controller_file)], stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL, start_new_session=True)
        def cleanup():
            if controller.poll() is None:
                controller.kill()
            controller.wait(timeout=3)
        self.addCleanup(cleanup)
        ready = self.project / "controller-ready"
        self.wait_for(ready.exists)
        guard = int(ready.read_text())
        child = self.child_pid()
        os.kill(controller.pid, signal.SIGKILL)
        controller.wait(timeout=3)
        self.wait_for(lambda: not self.alive(guard) and not self.alive(child))
        self.assertIsNone(self.manager._probe())

    def test_startup_requires_explicit_autostart_preference_and_never_installs(self):
        self.make_backend()
        with patch.object(self.manager, "_install", side_effect=AssertionError("Startup must not install")):
            self.assertFalse(self.manager.autostart()["accepted"])
            self.assertIsNone(self.manager._thread)
            self.write_config(auto_start=True)
            self.assertTrue(self.manager.autostart()["accepted"])
            self.wait_for(self.finished)
        self.assertTrue(self.manager.status()["running"])

    def test_concurrent_setup_and_close_cancel_owned_installer_tree(self):
        self.make_backend()
        # An actual long-running synthetic installer creates the same owned
        # process tree as pip; the manager must cancel its descendants too.
        def installer(backend, cpu):
            process = self.manager._spawn([sys.executable, str(backend / "main.py"), "--port", str(self.port)],
                                          installer=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            process.wait()
        with patch.object(self.manager, "_install", side_effect=installer):
            accepted = self.manager.install()
            self.assertEqual(accepted["task"]["status"], "queued")
            child = self.child_pid()
            self.assertEqual(self.manager.start()["error"], "busy")
            previous = self.manager._message
            self.manager.close()
        self.wait_for(lambda: not self.alive(child))
        self.assertIsNone(self.manager._server)
        self.assertEqual(self.manager._message, previous)
        self.assertEqual(self.manager.start()["error"], "closed")
        self.assertFalse(self.manager._config().get("auto_start", False))

    def test_source_origin_and_tracked_modifications_are_rejected(self):
        self.make_backend()
        self.assertEqual(self.manager._validate_backend(self.backend), self.backend)
        (self.backend / "main.py").write_text("raise RuntimeError('modified')\n")
        with self.assertRaisesRegex(ValueError, "modified source"):
            self.manager._validate_backend(self.backend)
        self.git("checkout", "--", "main.py")
        self.git("remote", "set-url", "origin", "https://example.test/untrusted.git")
        with self.assertRaisesRegex(ValueError, "official"):
            self.manager._validate_backend(self.backend)


if __name__ == "__main__":
    unittest.main()
