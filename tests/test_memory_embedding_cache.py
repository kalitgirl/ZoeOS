import unittest
from unittest.mock import Mock
from zoeos_integration.memory_embedding_cache import CachedEmbeddings


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.encoder = Mock()
        self.encoder.encode.return_value = [1.0, 0.0]
        self.cache = CachedEmbeddings(self.encoder, capacity=2)

    def test_reuse_and_copy(self):
        self.cache.encode("music")[0] = 0
        self.assertEqual(self.cache.encode("music"), [1,0])
        self.encoder.encode.assert_called_once_with("music")

    def test_eviction(self):
        for text in ("a","b","a","c","b"):
            self.cache.encode(text)
        self.assertEqual(self.encoder.encode.call_count, 4)
        self.assertEqual(self.cache.stats()["entries"], 2)

    def test_clear(self):
        self.cache.encode("music")
        self.cache.clear()
        self.cache.encode("music")
        self.assertEqual(self.encoder.encode.call_count, 2)

    def test_invalid_vector_not_cached(self):
        self.encoder.encode.return_value = [float("nan")]
        with self.assertRaises(ValueError):
            self.cache.encode("music")
        self.assertEqual(self.cache.stats()["entries"], 0)

    def test_retain_active_only(self):
        self.cache.encode("old")
        self.cache.encode("current")
        self.cache.retain(["current"])
        self.assertEqual(self.cache.stats()["entries"], 1)
        self.cache.encode("current")
        self.assertEqual(self.encoder.encode.call_count, 2)
        self.cache.encode("old")
        self.assertEqual(self.encoder.encode.call_count, 3)

    def test_full_inventory_and_query(self):
        cache = CachedEmbeddings(self.encoder)
        texts = [str(i) for i in range(352)]
        for query in ("query one", "query two"):
            cache.retain(texts)
            cache.encode(query)
            for text in texts:
                cache.encode(text)
        self.assertEqual(self.encoder.encode.call_count, 354)
