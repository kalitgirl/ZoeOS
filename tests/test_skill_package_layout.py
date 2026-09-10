"""Negative fixtures for the repository check; no runtime discovery changes."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from smoke_test_skill_package_layout import SkillPackageError, validate_packages


class SkillPackageLayoutTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "skills"
        self.root.mkdir()
        self.skill = self.add_package("example")

    def add_package(self, name, skill_id=None, status="registered"):
        directory = self.root / name
        directory.mkdir()
        (directory / "manifest.json").write_text(
            json.dumps({"skill_id": skill_id or name.replace("-", "_"), "status": status}),
            encoding="utf-8",
        )
        (directory / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: An example skill.\n---\n\n# Instructions\n",
            encoding="utf-8",
        )
        return directory

    def write_instructions(self, text):
        (self.skill / "SKILL.md").write_text(text, encoding="utf-8")

    def test_valid_packages_include_disabled_and_new_drop_in(self):
        self.add_package("future-skill", status="disabled")
        self.assertEqual(validate_packages(self.root), ["example", "future_skill"])

    def test_empty_root_is_rejected(self):
        empty = Path(self.temp.name) / "empty"
        empty.mkdir()
        with self.assertRaisesRegex(SkillPackageError, "no ZoeOS skill packages"):
            validate_packages(empty)

    def test_missing_instruction_file_is_rejected(self):
        (self.skill / "SKILL.md").unlink()
        with self.assertRaisesRegex(SkillPackageError, "missing SKILL.md"):
            validate_packages(self.root)

    def test_missing_manifest_is_not_silently_ignored(self):
        (self.skill / "manifest.json").unlink()
        with self.assertRaisesRegex(SkillPackageError, "missing manifest.json"):
            validate_packages(self.root)

    def test_empty_instructions_are_rejected(self):
        self.write_instructions(" \n")
        with self.assertRaisesRegex(SkillPackageError, "empty file"):
            validate_packages(self.root)

    def test_missing_frontmatter_is_rejected(self):
        self.write_instructions("# Instructions\n")
        with self.assertRaisesRegex(SkillPackageError, "missing YAML frontmatter"):
            validate_packages(self.root)

    def test_unclosed_frontmatter_is_rejected(self):
        self.write_instructions("---\nname: example\n")
        with self.assertRaisesRegex(SkillPackageError, "unclosed YAML frontmatter"):
            validate_packages(self.root)

    def test_name_must_match_folder(self):
        self.write_instructions("---\nname: another\ndescription: Example.\n---\nBody\n")
        with self.assertRaisesRegex(SkillPackageError, "name must match folder"):
            validate_packages(self.root)

    def test_empty_descriptions_are_rejected(self):
        for value in ("", '""', "''"):
            with self.subTest(value=value):
                self.write_instructions(f"---\nname: example\ndescription: {value}\n---\nBody\n")
                with self.assertRaisesRegex(SkillPackageError, "missing description"):
                    validate_packages(self.root)

    def test_frontmatter_without_instruction_body_is_rejected(self):
        self.write_instructions("---\nname: example\ndescription: Example.\n---\n")
        with self.assertRaisesRegex(SkillPackageError, "empty instruction body"):
            validate_packages(self.root)

    def test_duplicate_frontmatter_is_rejected(self):
        self.write_instructions("---\nname: wrong\nname: example\ndescription: Example.\n---\nBody\n")
        with self.assertRaisesRegex(SkillPackageError, "duplicate frontmatter key"):
            validate_packages(self.root)

    def test_invalid_manifest_json_is_rejected(self):
        (self.skill / "manifest.json").write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(SkillPackageError, "invalid JSON"):
            validate_packages(self.root)

    def test_non_object_manifest_is_rejected(self):
        (self.skill / "manifest.json").write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(SkillPackageError, "manifest must be an object"):
            validate_packages(self.root)

    def test_missing_or_invalid_skill_ids_are_rejected(self):
        for skill_id in (None, "", 42, [], "INVALID"):
            with self.subTest(skill_id=skill_id):
                (self.skill / "manifest.json").write_text(
                    json.dumps({"skill_id": skill_id}), encoding="utf-8",
                )
                with self.assertRaisesRegex(SkillPackageError, "invalid or missing skill_id"):
                    validate_packages(self.root)

    def test_duplicate_ids_include_disabled_packages(self):
        self.add_package("another", skill_id="example", status="disabled")
        with self.assertRaisesRegex(SkillPackageError, "duplicate skill_id"):
            validate_packages(self.root)

    def test_quoted_name_and_description_are_supported(self):
        self.write_instructions('---\nname: "example"\ndescription: "Example."\n---\nBody\n')
        self.assertEqual(validate_packages(self.root), ["example"])

    def test_optimized_python_still_rejects_missing_file(self):
        (self.skill / "SKILL.md").unlink()
        result = subprocess.run(
            [sys.executable, "-O", "-c",
             "import sys; from pathlib import Path; "
             "from smoke_test_skill_package_layout import validate_packages; "
             "validate_packages(Path(sys.argv[1]))", str(self.root)],
            cwd=Path(__file__).resolve().parent, capture_output=True, text=True,
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing SKILL.md", result.stderr)


if __name__ == "__main__":
    unittest.main()
