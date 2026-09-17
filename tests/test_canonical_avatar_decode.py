"""Decode the actual shipped image bytes; file existence alone missed corruption."""
import base64
import io
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'skills/zoeforge/jobs/zoe-nautical-v1/views/01_front.jpeg'


class CanonicalAvatarDecodeTests(unittest.TestCase):
    def assert_full_body_reference(self, raw):
        # Both consumers must embed the original pixels, never guessed repairs.
        self.assertEqual(raw, SOURCE.read_bytes())
        with Image.open(io.BytesIO(raw)) as image:
            image.verify()
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            self.assertEqual(image.format, 'JPEG')
            self.assertEqual(image.size, (932, 1536))
            self.assertGreater(max(ImageStat.Stat(image.convert('RGB')).stddev), 20)

    def test_web_avatar_embedded_image_fully_decodes(self):
        svg = ElementTree.parse(ROOT / 'zoeos_ui/assets/zoe_body.svg')
        image = svg.getroot().find('{http://www.w3.org/2000/svg}image')
        self.assertIsNotNone(image)
        media_type, encoded = image.attrib['href'].split(',', 1)
        self.assertEqual(media_type, 'data:image/jpeg;base64')
        self.assert_full_body_reference(base64.b64decode(encoded, validate=True))

    def test_native_avatar_embedded_image_fully_decodes(self):
        swift = (ROOT / 'macOS/ZoeOS/ZoeOS/CanonicalZoeAvatarPreview.swift').read_text()
        match = re.search(r'canonicalZoePreviewJPEGBase64\s*=\s*(?:"""(.*?)"""|"([^"]*)")', swift, re.S)
        self.assertIsNotNone(match)
        encoded = ''.join((match.group(1) or match.group(2)).split())
        self.assert_full_body_reference(base64.b64decode(encoded, validate=True))


if __name__ == '__main__':
    unittest.main()
