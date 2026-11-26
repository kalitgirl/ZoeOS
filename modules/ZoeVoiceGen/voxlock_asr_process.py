"""Research-only process supervisor for serial ASR requests."""
import math
import multiprocessing as mp
import os
import threading
import time


def _worker(pipe, factory, args):
    try:
        with factory(*args) as session:
            pipe.send(('ready', 0, None))
            while True:
                request, path = pipe.recv()
                pipe.send(('result', request, session.transcribe(path)))
    except (Exception, KeyboardInterrupt):
        pass
    finally:
        pipe.close()


def session_factory(backend, assets):
    from .voxlock_asr_session import Session, native_loader, onnx_loader
    from .voxlock_candidate import read_pcm
    from .voxlock_asr_benchmark import _tokens
    from .voxlock_asr_metrics import peak_rss_bytes
    if backend == 'native':
        from .voxlock_whisper_worker import model_id
        identity = model_id(assets[1], assets[2])
        loader = native_loader
    elif backend == 'onnx':
        from .voxlock_onnx_whisper_worker import model_id
        identity = model_id(assets[2])
        loader = onnx_loader
    else:
        raise ValueError('invalid_backend')
    return Session(identity, lambda: loader(*assets), read_pcm, _tokens, peak_rss_bytes)


class Supervisor:
    """One admitted request; no backlog. Recycle on any uncertain outcome."""
    def __init__(self, factory=session_factory, args=(), *, context=None):
        self._ctx = context or mp.get_context('spawn')
        self._factory, self._args = factory, args
        self._lock = threading.Lock()
        self._process = self._pipe = None
        self._sequence = 0
        self._closed = False

    def _stop(self):
        if self._pipe is not None:
            self._pipe.close()
            self._pipe = None
        p = self._process
        if p is not None:
            if p.is_alive():
                p.terminate()
            p.join(.5)
            if p.is_alive():
                p.kill()
                p.join(.5)
            if p.is_alive():
                raise RuntimeError('worker_stop_failed')
            p.close()
            self._process = None

    def _receive(self, deadline, cancel):
        while True:
            if cancel is not None and cancel.is_set():
                raise InterruptedError('request_cancelled')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('request_deadline')
            if self._pipe.poll(min(.02, remaining)):
                result = self._pipe.recv()
                if cancel is not None and cancel.is_set():
                    raise InterruptedError('request_cancelled')
                if time.monotonic() >= deadline:
                    raise TimeoutError('request_deadline')
                return result
            if not self._process.is_alive():
                raise RuntimeError('worker_exited')

    def transcribe(self, path, *, timeout=45, cancel=None):
        path = os.fsdecode(os.fspath(path))
        if not path or len(os.fsencode(path)) > 4096:
            raise ValueError('invalid_audio_path')
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 300:
            raise ValueError('invalid_timeout')
        if not self._lock.acquire(blocking=False):
            raise RuntimeError('worker_busy')
        try:
            if self._closed:
                raise RuntimeError('supervisor_closed')
            deadline = time.monotonic() + timeout
            if cancel is not None and cancel.is_set():
                raise InterruptedError('request_cancelled')
            try:
                if self._process is None:
                    parent, child = self._ctx.Pipe()
                    self._pipe = parent
                    p = self._ctx.Process(target=_worker, args=(child, self._factory, self._args), daemon=True)
                    try:
                        p.start()
                    finally:
                        child.close()
                    self._process = p
                    if self._receive(deadline, cancel) != ('ready', 0, None):
                        raise RuntimeError('invalid_worker_handshake')
                self._sequence += 1
                request = self._sequence
                self._pipe.send((request, path))
                kind, received, payload = self._receive(deadline, cancel)
                if kind != 'result' or received != request or not isinstance(payload, dict):
                    raise RuntimeError('invalid_worker_response')
                return {'request_id': request, 'result': payload, 'production_ready': False}
            except BaseException:
                self._stop()
                raise
        finally:
            self._lock.release()

    def close(self):
        with self._lock:
            self._closed = True
            self._stop()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
