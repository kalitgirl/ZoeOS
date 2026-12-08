import unittest
from zoeos_integration.memory_embeddings import LocalEmbeddings


class ResourceTests(unittest.TestCase):
    def test_invalid_threads(self):
        for value in (0, 5, -1, True, "2"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "invalid_embedding_threads"):
                    LocalEmbeddings("/missing", threads=value)
