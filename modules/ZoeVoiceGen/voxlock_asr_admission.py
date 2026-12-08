"""Research-only generation-aware admission for the RC60 ASR supervisor."""
from dataclasses import dataclass
import threading


@dataclass(frozen=True)
class Ticket:
    generation: int
    sequence: int


class Admission:
    """One outstanding request, no queue; no conversation side effects."""
    def __init__(self, supervisor):
        self._supervisor = supervisor
        self._lock = threading.Lock()
        self._generation = 0
        self._sequence = 0
        self._active = None
        self._completed = None
        self._open = False
        self._closed = False

    def begin(self):
        with self._lock:
            if self._closed:
                raise RuntimeError('admission_closed')
            if self._active is not None:
                self._active[1].set()
            self._generation += 1
            self._open = True
            self._completed = None
            return self._generation

    def cancel(self, generation):
        with self._lock:
            if type(generation) is not int or generation != self._generation or self._closed or not self._open:
                return False
            self._generation += 1
            self._open = False
            self._completed = None
            if self._active is not None:
                self._active[1].set()
            return True

    def transcribe(self, generation, path, *, timeout=45):
        with self._lock:
            if self._closed or not self._open or type(generation) is not int or generation <= 0 or generation != self._generation:
                raise RuntimeError('stale_generation')
            if self._active is not None:
                raise RuntimeError('admission_busy')
            self._completed = None
            self._sequence += 1
            ticket = Ticket(generation, self._sequence)
            event = threading.Event()
            self._active = (ticket, event)
        try:
            response = self._supervisor.transcribe(path, timeout=timeout, cancel=event)
            with self._lock:
                if self._closed or event.is_set() or generation != self._generation:
                    raise InterruptedError('stale_result')
                self._completed = ticket
                return {'ticket': ticket, 'response': response, 'production_ready': False}
        finally:
            with self._lock:
                self._active = None

    def current(self, ticket):
        """Advisory only: final consumer must revalidate under its own commit lock."""
        with self._lock:
            return ticket is not None and ticket is self._completed

    def claim(self, ticket):
        """Atomically consume an exact completed ticket once; no external side effects."""
        with self._lock:
            if ticket is None or ticket is not self._completed:
                return False
            self._completed = None
            return True

    def close(self):
        with self._lock:
            self._closed = True
            self._open = False
            self._completed = None
            self._generation += 1
            if self._active is not None:
                self._active[1].set()
        self._supervisor.close()
