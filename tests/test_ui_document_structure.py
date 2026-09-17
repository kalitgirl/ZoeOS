"""Guard the single dashboard document and features retained by the avatar repair."""

from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DocumentParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = Counter()
        self.ends = Counter()
        self.ids = Counter()
        self.scripts = Counter()
        self.stylesheets = set()
        self.shells = 0
        self.avatar_images = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags[tag] += 1
        if attrs.get("id"):
            self.ids[attrs["id"]] += 1
        if "app-shell" in attrs.get("class", "").split():
            self.shells += 1
        if tag == "script" and attrs.get("src"):
            self.scripts[attrs["src"]] += 1
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.add(attrs.get("href"))
        if tag == "img" and "zoe-body" in attrs.get("class", "").split():
            self.avatar_images.append(attrs)

    def handle_endtag(self, tag):
        self.ends[tag] += 1


class UIDocumentStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = DocumentParser()
        cls.document.feed((ROOT / "zoeos_ui/web/index.html").read_text(encoding="utf-8"))
        cls.document.close()

    def test_one_complete_dashboard_document(self):
        for tag in ("html", "head", "body", "main", "form"):
            with self.subTest(tag=tag):
                self.assertEqual(self.document.tags[tag], 1)
                self.assertEqual(self.document.ends[tag], 1)
        self.assertEqual(self.document.shells, 1)

    def test_ids_and_external_scripts_are_unique(self):
        self.assertEqual({key: count for key, count in self.document.ids.items() if count > 1}, {})
        self.assertEqual({key: count for key, count in self.document.scripts.items() if count > 1}, {})

    def test_current_feature_scripts_are_retained(self):
        for script in (
            "app.js", "rig.js", "rig-status.js", "neon-dashboard.js",
            "voice-output.js", "voice-attachments.js", "cognitive-status.js", "zoecode.js",
        ):
            with self.subTest(script=script):
                self.assertEqual(self.document.scripts[f"/web/{script}"], 1)
        for stylesheet in ("rig.css", "persistent-presence.css", "voice-attachments.css", "cognitive-status.css"):
            with self.subTest(stylesheet=stylesheet):
                self.assertIn(f"/web/{stylesheet}", self.document.stylesheets)

    def test_voice_cognitive_and_zoecode_controls_are_retained(self):
        for element_id in (
            "zoeAvatar", "zoeCanvas", "chatForm", "chatInput", "voiceArtifactTray",
            "chatAttachmentTray", "chatAttachmentInput", "attachBtn", "voiceOutputStatus",
            "cognitiveMode", "cognitiveProviderStatus", "zoecodePanel", "zoecodeContent",
            "zoecodeStatus", "zoecodeApply",
        ):
            with self.subTest(element_id=element_id):
                self.assertEqual(self.document.ids[element_id], 1)

    def test_static_avatar_uses_the_canonical_image(self):
        self.assertEqual(len(self.document.avatar_images), 1)
        self.assertEqual(self.document.avatar_images[0].get("src"), "/assets/zoe_body.svg")

    def test_agent_task_entry_replaces_the_canned_conversation(self):
        source = (ROOT / "zoeos_ui/web/index.html").read_text(encoding="utf-8")
        self.assertIn('aria-label="Work with Zoe"', source)
        self.assertIn("Zoe is your AI agent", source)
        self.assertIn("Describe a task", source)
        self.assertIn('aria-label="Give Zoe a task or ask a question"', source)
        self.assertNotIn("Chat with Zoe", source)
        self.assertNotIn('class="chat-thread"', source)
        self.assertNotIn("A bit stressed tbh", source)

    def test_neon_layout_respects_hidden_and_fixed_chat_bounds(self):
        css = (ROOT / "zoeos_ui/web/neon-dashboard.css").read_text()
        self.assertIn("[hidden] { display: none !important; }", css)
        chat = css.split(".neon-chatbox{", 1)[1].split("}", 1)[0]
        self.assertIn("width:auto", chat)
        self.assertIn("transform:none", chat)
        self.assertIn("z-index:60", chat)


if __name__ == "__main__":
    unittest.main()
