import unittest
from unittest.mock import patch
from zoeos_integration.research_feed import parse_feed, collect_feed


class FeedTests(unittest.TestCase):
    def test_atom(self):
        xml = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>p1</id><title>New model</title><link href="https://example.org/p1"/><summary>Improved speech</summary></entry></feed>'
        findings = parse_feed(xml)
        self.assertEqual(findings[0]["identifier"], "p1")
        self.assertEqual(findings[0]["capability"], "unclassified")

    def test_rss_rejects_insecure_item(self):
        xml = '<rss><channel><item><title>A</title><link>http://example.org/a</link></item></channel></rss>'
        self.assertEqual(parse_feed(xml), [])

    def test_dtd_rejected(self):
        with self.assertRaises(ValueError):
            parse_feed('<!DOCTYPE foo><rss/>')

    def test_feed_url_requires_https(self):
        with self.assertRaises(ValueError):
            collect_feed("http://example.org/feed")


if __name__ == "__main__":
    unittest.main()
