"""Research-only, single-flight, explicitly enrolled VoxLock streaming lifecycle."""
import threading

from .voxlock_candidate import RATE, VERSION, verify_models

MAX_CHUNK = RATE
MAX_TOTAL = 30 * RATE
MAX_PENDING = 4096


def _audio(value, minimum, maximum):
    import numpy as np
    if (not isinstance(value, np.ndarray) or value.ndim != 1
            or not np.issubdtype(value.dtype, np.floating)
            or not minimum <= len(value) <= maximum
            or not np.isfinite(value).all() or np.any(np.abs(value) > 1)):
        raise ValueError('invalid_stream_audio')
    return value.astype(np.float32, copy=True)


class StreamingIsolation:
    """Keep a trusted local model resident, but discard stream state at each end.

    Synchronous research interface. Cancellation cannot preempt a running
    inference call. Previously returned chunks are provisional until finish.
    """
    def __init__(self, directory, hashes):
        root = verify_models(directory, hashes)
        import voxlock
        if voxlock.__version__ != VERSION:
            raise ValueError('unsupported_voxlock_version')
        engine = voxlock.VoxLock(model_dir=str(root), precision='int8', threads=1)
        if any(s.get_providers() != ['CPUExecutionProvider'] for s in (engine.enroll, engine.chunk)):
            raise ValueError('cpu_only_runtime_required')
        self._engine = engine
        self._lock = threading.Lock()
        self._generation = 0
        self._stream = None
        self._next = self._input = self._output = 0

    def _reset(self):
        self._stream = None
        self._next = self._input = self._output = 0

    def _check(self, generation, sequence):
        if type(generation) is not int or generation != self._generation or self._stream is None:
            raise ValueError('inactive_stream_generation')
        if type(sequence) is not int or sequence != self._next:
            raise ValueError('unexpected_chunk_sequence')

    def begin(self, enrollment):
        import numpy as np
        with self._lock:
            if self._stream is not None:
                raise RuntimeError('stream_busy')
            sample = _audio(enrollment, 5*RATE, 30*RATE)
            if not np.any(sample):
                raise ValueError('silent_enrollment')
            self._stream = self._engine.stream(sample)
            self._generation += 1
            return self._generation

    def push(self, generation, sequence, chunk):
        with self._lock:
            self._check(generation, sequence)
            try:
                audio = _audio(chunk, 1, MAX_CHUNK)
                total = self._input + len(audio)
                if total > MAX_TOTAL:
                    raise ValueError('stream_duration_limit')
                result = _audio(self._stream.push(audio, frames_per_run=16), 0, total-self._output)
                emitted = self._output + len(result)
                if total-emitted > MAX_PENDING:
                    raise ValueError('stream_buffer_limit')
                self._input, self._output = total, emitted
                self._next += 1
                return result
            except Exception:
                self._reset()
                raise

    def finish(self, generation, sequence):
        with self._lock:
            self._check(generation, sequence)
            try:
                if self._input < RATE:
                    raise ValueError('stream_too_short')
                pending = self._input-self._output
                return _audio(self._stream.flush(), pending, pending)
            finally:
                self._reset()

    def cancel(self, generation):
        with self._lock:
            if type(generation) is not int or generation != self._generation or self._stream is None:
                return False
            self._reset()
            return True
