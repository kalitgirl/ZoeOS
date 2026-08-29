import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = ROOT / "skills"
NAME_RE = re.compile(r"^[a-z0-9-]+$")


def frontmatter(text: str, source: Path) -> dict[str, str]:
    lines = text.splitlines()
    assert lines and lines[0] == "---", f"{source}: missing YAML frontmatter"
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise AssertionError(f"{source}: unclosed YAML frontmatter") from exc
    values: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        assert separator, f"{source}: invalid frontmatter line {line!r}"
        values[key.strip()] = value.strip()
    return values


def main() -> None:
    manifests = sorted(SKILLS_ROOT.glob("*/manifest.json"))
    assert manifests, "no ZoeOS skill packages found"
    checked: list[str] = []
    for manifest_path in manifests:
        skill_dir = manifest_path.parent
        instructions_path = skill_dir / "SKILL.md"
        assert instructions_path.is_file(), f"{skill_dir}: missing SKILL.md"
        instructions = instructions_path.read_text(encoding="utf-8")
        assert instructions.strip(), f"{instructions_path}: empty file"
        metadata = frontmatter(instructions, instructions_path)
        assert metadata.get("name") == skill_dir.name, (
            f"{instructions_path}: name must match folder {skill_dir.name!r}"
        )
        assert NAME_RE.fullmatch(metadata["name"]), f"{instructions_path}: invalid name"
        assert metadata.get("description"), f"{instructions_path}: missing description"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest.get("skill_id"), f"{manifest_path}: missing skill_id"
        checked.append(manifest["skill_id"])
    print(json.dumps({"skill_package_layout": "pass", "skills": checked}, indent=2))


if __name__ == "__main__":
    main()
