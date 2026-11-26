"""Session-owned local memory facade. Callers must enforce owner authorisation."""
from threading import RLock
from .memory_embedding_cache import CachedEmbeddings
from .memory_hybrid import hybrid_recall
from .memory_dynamic_associations import associations
from .memory_timeline import timeline
from .memory_importance_feedback import ImportanceFeedback


class MemoryController:
    def __init__(self, memory, encoder=None):
        self.memory = memory
        self.encoder = CachedEmbeddings(encoder) if encoder is not None else None
        self.feedback = ImportanceFeedback()
        self.lock = RLock()

    def recall(self, query, *, limit=6):
        with self.lock:
            result = hybrid_recall(self.memory, query, encoder=self.encoder, limit=limit)
            for item in result["results"]:
                if item["kind"] == "fact":
                    record = item["record"]
                    baseline = record.get("salience", {}).get("score", record.get("importance", 2)*20)
                    item["adjusted_importance"] = self.feedback.score(self.memory, record["id"], baseline)
            result["associations"] = associations(self.memory, query)
            return result

    def timeline(self, query="", **bounds):
        with self.lock:
            return timeline(self.memory, query, **bounds)

    def preview_correction(self, statement):
        from .memory_corrections import preview
        with self.lock:
            return preview(self.memory, statement)

    def mark_importance(self, fact_id, *, important):
        with self.lock:
            return self.feedback.adjust(self.memory, fact_id, important=important)

    def forget(self, memory_id):
        with self.lock:
            try:
                return self.memory.forget(memory_id)
            finally:
                self._clear_derived()

    def clear(self):
        with self.lock:
            try:
                self.memory.clear()
            finally:
                self._clear_derived()

    def _clear_derived(self):
        if self.encoder is not None:
            self.encoder.clear()
        self.feedback.clear()
