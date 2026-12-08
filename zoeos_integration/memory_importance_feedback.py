"""Session-only explicit feedback; never changes retention or factual confidence."""
from collections import OrderedDict
from threading import RLock


class ImportanceFeedback:
    def __init__(self):
        self._scores = OrderedDict()
        self._lock = RLock()

    def adjust(self, memory, fact_id, *, important):
        if not isinstance(fact_id, str) or not fact_id or len(fact_id)>128:
            raise ValueError("invalid_fact_id")
        if type(important) is not bool:
            raise ValueError("invalid_feedback")
        with self._lock:
            active = {r["id"] for r in memory.inventory()["facts"]}
            self._prune(active)
            if fact_id not in active:
                raise ValueError("inactive_fact")
            score = max(-20, min(20, self._scores.get(fact_id, 0) + (5 if important else -5)))
            self._scores[fact_id] = score
            self._scores.move_to_end(fact_id)
            while len(self._scores)>256:
                self._scores.popitem(last=False)
            return score

    def _prune(self, active):
        for key in list(self._scores):
            if key not in active:
                del self._scores[key]

    def score(self, memory, fact_id, baseline):
        if type(baseline) is not int or not 0 <= baseline <= 100:
            raise ValueError("invalid_baseline")
        with self._lock:
            active = {r["id"] for r in memory.inventory()["facts"]}
            self._prune(active)
            if fact_id not in active:
                return None
            return max(0, min(100, baseline + self._scores.get(fact_id, 0)))

    def clear(self):
        with self._lock:
            self._scores.clear()
