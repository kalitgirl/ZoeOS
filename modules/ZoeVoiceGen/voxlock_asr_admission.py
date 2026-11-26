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
        self._closed = False

    def begin(self):
        with self._lock:
            if self._closed:
                raise RuntimeError('admission_closed')
            if self._active is not None:
                self._active[1].set()
            self._generation += 1
            return self._generation

    def cancel(self, generation):
        with self._lock:
            if type(generation) is not int or generation != self._generation or self._closed:
                return False
            self._generation += 1
            if self._active is not None:
                self._active[1].set()
            return True

    def transcribe(self, generation, path, *, timeout=45):
        with self._lock:
            if self._closed or type(generation) is not int or generation <= 0 or generation != self._generation:
                raise RuntimeError('stale_generation')
            if self._active is not None:
                raise RuntimeError('admission_busy')
            self._sequence += 1
            ticket = Ticket(generation, self._sequence)
            event = threading.Event()
            self._active = (ticket, event)
        try:
            response = self._supervisor.transcribe(path, timeout=timeout, cancel=event)
            with self._lock:
                if self._closed or event.is_set() or generation != self._generation:
                    raise InterruptedError('stale_result')
                return {'ticket': ticket, 'response': response, 'production_ready': False}
        finally:
            with self._lock:
                self._active = None

    def current(self, ticket):
        """Advisory only: final consumer must revalidate under its own commit lock."""
        with self._lock:
            return (not self._closed and isinstance(ticket, Ticket)
                    and ticket.generation == self._generation
                    and ticket.sequence == self._sequence)

    def close(self):
        with self._lock:
            self._closed = True
            self._generation += 1
            if self._active is not None:
                self._active[1].set()
        self._supervisor.close()
