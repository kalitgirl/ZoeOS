import tempfile
import unittest
from zoeos_integration.memory_embeddings import cosine, LocalEmbeddings


class EmbeddingTests(unittest.TestCase):
    def test_similarity(self):
        self.assertAlmostEqual(cosine([1,2], [2,4]), 1)
        self.assertAlmostEqual(cosine([1,0], [0,1]), 0)
        self.assertAlmostEqual(cosine([1,0], [-1,0]), -1)

    def test_invalid(self):
        for a,b in [([], []), ([1], [1,2]), ([float("nan")], [1])]:
            with self.assertRaises(ValueError):
                cosine(a,b)

    def test_missing_model(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                LocalEmbeddings(directory)
