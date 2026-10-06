"""App-owned asynchronous ComfyUI installation and process lifecycle.

Browser requests select only install/start. Paths and child command arguments
come from local configuration and validated backend checkouts.
"""
from __future__ import annotations

import ast
import copy
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import threading
import time
from typing import Callable
from urllib.request import urlopen
import uuid


class BackendManager:
    def __init__(self, project_root: str | Path, on_configured: Callable[[], None] | None = None,
                 *, port: int = 8188, startup_timeout: float = 60):
        self.project_root = Path(project_root).resolve()
        self.runtime = self.project_root / ".zoeos_runtime" / "animation"
        self.managed_root = self.runtime / "backend" / "ComfyUI"
        self.config_path = self.runtime / "backend.json"
        self.url = f"http://127.0.0.1:{port}"
        self.port = port
        self.startup_timeout = startup_timeout
        self.on_configured = on_configured
        upstreams = self.project_root / "Zoeanimation" / "config" / "upstreams.json"
        self.version = json.loads(upstreams.read_text())["upstreams"]["comfyui"]["recommended_version"]
        self._lock = threading.RLock()
        self._closing = threading.Event()
        self._busy = False
        self._task = None
        self._phase = "not_installed"
        self._message = "Install the video backend to connect ZoeOS animation."
        self._thread = None
        self._installer = None
        self._server = None

    def _config(self) -> dict:
        try:
            if self.config_path.stat().st_size > 32768:
                return {}
            value = json.loads(self.config_path.read_text())
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _validate_backend(self, backend: Path) -> Path:
        backend = backend.expanduser().resolve()
        if backend.is_relative_to(self.project_root) and backend != self.managed_root:
            raise ValueError("Backend location must be the managed directory or an external checkout")
        main = backend / "main.py"
        python = backend / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not main.is_file() or main.is_symlink() or not python.is_file() or not (backend / ".venv/pyvenv.cfg").is_file():
            raise ValueError("ComfyUI entrypoint or isolated Python environment is missing")
        if os.name != "nt" and not os.access(python, os.X_OK):
            raise ValueError("ComfyUI Python environment is not executable")
        def git(*args):
            return subprocess.check_output(["git", "-C", str(backend), *args], text=True,
                                           stderr=subprocess.DEVNULL, timeout=5).strip()
        origin = git("remote", "get-url", "origin").lower().removesuffix(".git")
        if origin not in {"https://github.com/comfy-org/comfyui", "https://github.com/comfyanonymous/comfyui"}:
            raise ValueError("Backend is not an official ComfyUI checkout")
        if git("rev-parse", "HEAD") != git("rev-parse", f"refs/tags/v{self.version}^{{commit}}"):
            raise ValueError("Backend does not match ZoeOS's supported ComfyUI release")
        if git("status", "--porcelain", "--untracked-files=no"):
            raise ValueError("Backend checkout contains modified source files")
        tree = ast.parse((backend / "comfyui_version.py").read_text())
        versions = [node.value.value for node in tree.body if isinstance(node, ast.Assign)
                    and isinstance(node.value, ast.Constant)
                    and any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)]
        if self.version not in versions:
            raise ValueError("Backend version declaration does not match the supported release")
        return backend

    def _backend(self) -> Path | None:
        saved = self._config().get("comfyui_root")
        candidates = [Path(saved)] if isinstance(saved, str) and saved else []
        if self.managed_root not in candidates:
            candidates.append(self.managed_root)
        for path in candidates:
            try:
                return self._validate_backend(path)
            except (OSError, ValueError, SyntaxError, subprocess.SubprocessError):
                pass
        return None

    def _probe(self) -> dict | None:
        try:
            with urlopen(self.url + "/system_stats", timeout=.5) as response:
                raw = response.read(65537)
            if len(raw) > 65536:
                return None
            stats = json.loads(raw)
            if stats.get("system", {}).get("comfyui_version") != self.version:
                return None
            return stats
        except (OSError, ValueError, AttributeError):
            return None

    def _cpu_required(self) -> bool:
        if platform.system() == "Darwin" and platform.machine().lower() in {"arm64", "aarch64"}:
            return False
        nvidia = shutil.which("nvidia-smi")
        if nvidia:
            try:
                result = subprocess.run([nvidia, "-L"], capture_output=True, text=True, timeout=3)
                if result.returncode == 0 and result.stdout.strip():
                    return False
            except (OSError, subprocess.SubprocessError):
                pass
        return True

    def status(self) -> dict:
        backend, stats = self._backend(), self._probe()
        with self._lock:
            running = stats is not None
            if not self._busy and self._phase != "failed":
                self._phase = "running" if running else "installed" if backend else "not_installed"
                self._message = ("Video backend is connected." if running else
                                 "Video backend is installed. Start it to connect ZoeOS." if backend else
                                 "Install the video backend to connect ZoeOS animation.")
            task = copy.deepcopy(self._task)
            phase, message = self._phase, self._message
        devices = stats.get("devices", []) if stats else []
        accelerator = next((device.get("type") for device in devices if device.get("type") != "cpu"), None)
        return {"ok": True, "installed": backend is not None, "running": running,
                "phase": phase, "message": message, "task": task, "backend_url": self.url,
                "managed": backend == self.managed_root if backend else False,
                "auto_start": self._config().get("auto_start") is True,
                "capability": {"mode": "gpu" if accelerator else "cpu" if stats else "unknown",
                               "accelerator": accelerator, "generation_ready": False,
                               "message": "Generation also requires compatible Wan base models, encoder, VAE and suitable hardware."}}

    def install(self) -> dict:
        return self._accept("install", explicit=True)

    def start(self) -> dict:
        return self._accept("start", explicit=True)

    def autostart(self) -> dict:
        # Startup never installs or downloads, and requires a prior explicit choice.
        config = self._config()
        saved = config.get("comfyui_root")
        candidate = Path(saved).expanduser() if isinstance(saved, str) and saved else self.managed_root
        if config.get("auto_start") is not True or not (candidate / "main.py").is_file():
            return {"ok": True, "accepted": False, "message": "Automatic startup is not enabled."}
        # Full checkout validation runs inside the background task, keeping
        # ordinary ZoeOS startup independent of git/environment probe latency.
        return self._accept("start", explicit=False)

    def _accept(self, action: str, *, explicit: bool) -> dict:
        with self._lock:
            if self._closing.is_set():
                return {"ok": False, "accepted": False, "error": "closed", "message": "ZoeOS is shutting down."}
            if self._busy:
                return {"ok": False, "accepted": False, "error": "busy", "message": "Backend setup is already running.", "task": copy.deepcopy(self._task)}
            self._busy = True
            self._phase = "installing" if action == "install" else "starting"
            self._message = "Preparing video backend installation." if action == "install" else "Starting the video backend."
            self._task = {"id": uuid.uuid4().hex, "action": action, "status": "queued",
                          "phase": self._phase, "message": self._message}
            accepted = copy.deepcopy(self._task)
            self._thread = threading.Thread(target=self._work, args=(action, explicit), daemon=True,
                                            name="zoeos-video-backend")
            self._thread.start()
            return {"ok": True, "accepted": True, "task": accepted}

    def _progress(self, phase: str, message: str, status: str = "running") -> None:
        with self._lock:
            if self._closing.is_set():
                return
            self._phase, self._message = phase, message[:500]
            self._task.update(phase=phase, message=self._message, status=status)

    def _configure(self, backend: Path, *, cpu: bool, explicit: bool) -> None:
        # Reconstruct fixed launch arguments; never execute saved launch_command.
        config = self._config()
        config.update(comfyui_url=self.url, comfyui_root=str(backend), models_path=str(backend / "models"), cpu=cpu)
        if explicit:
            config["auto_start"] = True
        with self._lock:
            if self._closing.is_set():
                raise RuntimeError("ZoeOS is shutting down")
            self.runtime.mkdir(parents=True, exist_ok=True)
            temporary = self.config_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(config, indent=2) + "\n")
            temporary.chmod(0o600)
            temporary.replace(self.config_path)
            if self.on_configured:
                self.on_configured()

    def _spawn(self, command: list[str], *, installer: bool, **kwargs) -> subprocess.Popen:
        with self._lock:
            if self._closing.is_set():
                raise RuntimeError("ZoeOS is shutting down")
            read_fd = write_fd = None
            result_path = None
            if os.name == "posix":
                self.runtime.mkdir(parents=True, exist_ok=True)
                read_fd, write_fd = os.pipe()
                result_path = self.runtime / ("child-result-" + uuid.uuid4().hex + ".json")
                wrapped = [sys.executable, "-u", str(Path(__file__).resolve()), "--guard", str(read_fd), str(result_path), "--", *command]
                options = {"start_new_session": True, "pass_fds": (read_fd,)}
            else:
                wrapped = command
                options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            try:
                process = subprocess.Popen(wrapped, **options, **kwargs)
            except BaseException:
                if write_fd is not None:
                    os.close(write_fd)
                raise
            finally:
                if read_fd is not None:
                    os.close(read_fd)
            process._zoeos_parent_pipe = write_fd
            process._zoeos_result_path = result_path
            process._zoeos_stop_lock = threading.Lock()
            if installer:
                self._installer = process
            else:
                self._server = process
                if result_path is not None:
                    threading.Thread(target=self._watch_server, args=(process,), daemon=True,
                                     name="zoeos-video-lifetime").start()
            return process

    def _watch_server(self, process: subprocess.Popen) -> None:
        while not self._closing.wait(.1):
            if process._zoeos_result_path.exists() or process.poll() is not None:
                self._stop(process)
                with self._lock:
                    if self._server is process:
                        self._server = None
                        if not self._closing.is_set():
                            self._phase = "failed"
                            self._message = "Video backend exited. Check its server log, then start it again."
                return

    def _exit_code(self, process: subprocess.Popen) -> int:
        result = getattr(process, "_zoeos_result_path", None)
        if result is None:
            return process.wait()
        deadline = time.monotonic() + 3
        while not result.exists():
            if self._closing.wait(.02) or process.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("Backend installation process stopped unexpectedly.")
        return json.loads(result.read_text())["returncode"]

    def _install(self, backend: Path, cpu: bool) -> None:
        self.runtime.mkdir(parents=True, exist_ok=True)
        command = [sys.executable, "-m", "Zoeanimation.install_comfyui", "--backend-root", str(backend)]
        if cpu:
            command.append("--cpu")
        environment = dict(os.environ, PYTHONUNBUFFERED="1", PIP_NO_INPUT="1", GIT_TERMINAL_PROMPT="0")
        process = self._spawn(command, installer=True, cwd=self.project_root, env=environment,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        try:
            with (self.runtime / "backend-setup.log").open("a", encoding="utf-8") as log:
                for line in process.stdout:
                    log.write(line)
                    log.flush()
                    message = line.strip()
                    if message and not message.startswith(('"', "{", "}", "[", "]")):
                        self._progress("installing", message)
            if self._exit_code(process) != 0:
                raise RuntimeError("Installation failed. See the video backend installation log for details.")
        finally:
            self._stop(process)
            process.stdout.close()
            with self._lock:
                if self._installer is process:
                    self._installer = None

    def _work(self, action: str, explicit: bool) -> None:
        try:
            if self._closing.is_set():
                return
            self._progress("installing" if action == "install" else "starting", self._message)
            backend = self._backend()
            cpu = self._config().get("cpu")
            if type(cpu) is not bool:
                cpu = self._cpu_required()
            if action == "install":
                # Re-run the idempotent installer even after a partially failed
                # attempt left a checkout and venv. This repairs missing weights
                # and dependencies instead of repeatedly starting an incomplete backend.
                backend = backend or self.managed_root
                self._install(backend, cpu)
                backend = self._validate_backend(backend)
            elif backend is None:
                raise RuntimeError("Install the video backend before starting it.")
            self._configure(backend, cpu=cpu, explicit=explicit)
            self._progress("starting", "Starting the video backend.")
            if self._probe() is None:
                # Validation is repeated immediately before executing local code.
                backend = self._validate_backend(backend)
                python = backend / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
                command = [str(python), str(backend / "main.py"), "--listen", "127.0.0.1", "--port", str(self.port), "--disable-auto-launch"]
                if cpu:
                    command.append("--cpu")
                with self._lock:
                    process = self._server if self._server is not None and self._server.poll() is None else None
                if process is None:
                    with (self.runtime / "backend-server.log").open("ab") as log:
                        process = self._spawn(command, installer=False, cwd=backend, stdin=subprocess.DEVNULL,
                                              stdout=log, stderr=subprocess.STDOUT)
                deadline = time.monotonic() + self.startup_timeout
                while self._probe() is None:
                    if self._closing.wait(.2):
                        return
                    if process.poll() is not None:
                        raise RuntimeError("Video backend could not start. Check the backend server log and port 8188.")
                    if time.monotonic() >= deadline:
                        self._stop(process)
                        raise RuntimeError("Video backend startup timed out. Check the backend server log.")
            self._progress("running", "Video backend is connected. Model and hardware readiness are checked separately.", "completed")
        except (OSError, ValueError, RuntimeError, SyntaxError, subprocess.SubprocessError) as exc:
            self._progress("failed", str(exc), "failed")
        finally:
            with self._lock:
                self._busy = False

    @staticmethod
    def _stop(process: subprocess.Popen) -> None:
        lock = getattr(process, "_zoeos_stop_lock", threading.Lock())
        with lock:
            if getattr(process, "_zoeos_stopped", False):
                return
            try:
                descriptor = getattr(process, "_zoeos_parent_pipe", None)
                process._zoeos_parent_pipe = None
                if descriptor is not None:
                    # A live guardian owns the session. EOF makes it kill its
                    # own group, covering parent death without trusting stale PIDs.
                    os.close(descriptor)
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                elif os.name == "nt":
                    if process.poll() is None:
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, timeout=5)
                else:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
                    # Synthetic callers without guardians are stopped while
                    # their known group is current, including TERM-ignoring children.
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                process.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                pass
            finally:
                process._zoeos_stopped = True
                result = getattr(process, "_zoeos_result_path", None)
                if result is not None:
                    result.unlink(missing_ok=True)

    def close(self) -> None:
        with self._lock:
            self._closing.set()
            processes = [process for process in (self._installer, self._server) if process is not None]
            thread = self._thread
        for process in processes:
            self._stop(process)
        with self._lock:
            self._installer = self._server = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)


def _guard_main() -> None:
    """Keep an owned session leader live until its controller releases the pipe."""
    if os.name != "posix" or os.getpgrp() != os.getpid() or sys.argv[4] != "--":
        raise RuntimeError("Invalid video backend lifetime guard")
    descriptor, result_path = int(sys.argv[2]), Path(sys.argv[3])
    def watch_parent():
        try:
            while os.read(descriptor, 1):
                pass
        finally:
            os.killpg(os.getpid(), signal.SIGKILL)
    threading.Thread(target=watch_parent, daemon=True).start()
    child = subprocess.Popen(sys.argv[5:], close_fds=True)
    # Only the real child retains stdout/stderr. Its completion therefore closes
    # the installer stream even though this guardian retains the ownership lease.
    os.close(1)
    os.close(2)
    code = child.wait()
    temporary = result_path.with_suffix(".tmp")
    temporary.write_text(json.dumps({"returncode": code}))
    temporary.replace(result_path)
    threading.Event().wait()


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "--guard":
    _guard_main()
