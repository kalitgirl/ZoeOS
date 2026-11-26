"""Ephemeral per-encoder cache. Never persist text or vectors to disk."""
from collections import OrderedDict
import hashlib
import math
import threading


class CachedEmbeddings:
    def __init__(self, encoder, *, capacity=353):
        if type(capacity) is not int or not 1 <= capacity <= 512:
            raise ValueError("invalid_cache_capacity")
        self._encoder = encoder
        self._capacity = capacity
        self._cache = OrderedDict()
        self._lock = threading.RLock()
        self.hits = self.misses = 0

    def encode(self, text):
        if not isinstance(text, str) or not text.strip() or len(text)>8192:
            raise ValueError("invalid_embedding_text")
        key = hashlib.sha256(text.encode("utf-8")).digest()
        with self._lock:
            if key in self._cache:
                self.hits += 1
                self._cache.move_to_end(key)
                return list(self._cache[key])
            self.misses += 1
            vector = tuple(float(x) for x in self._encoder.encode(text))
            if not 1 <= len(vector) <= 4096 or not all(math.isfinite(x) for x in vector):
                raise ValueError("invalid_cached_embedding")
            self._cache[key] = vector
            if len(self._cache) > self._capacity:
                self._cache.popitem(last=False)
            return list(vector)

    def contains(self, text):
        key = hashlib.sha256(text.encode("utf-8")).digest()
        with self._lock:
            return key in self._cache

    def retain(self, texts):
        """Drop vectors not associated with the supplied active text snapshot."""
        keys = {hashlib.sha256(text.encode("utf-8")).digest() for text in texts}
        with self._lock:
            for key in list(self._cache):
                if key not in keys:
                    del self._cache[key]

    def clear(self):
        with self._lock:
            self._cache.clear()
            self.hits = self.misses = 0

    def stats(self):
        with self._lock:
            return {"entries": len(self._cache), "hits": self.hits,
                    "misses": self.misses, "capacity": self._capacity}
