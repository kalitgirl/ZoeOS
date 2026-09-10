import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = ROOT / "skills"
NAME_RE = re.compile(r"^[a-z0-9-]+$")
SKILL_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


class SkillPackageError(ValueError):
    """A repository skill is missing a required file or package field."""


def require(condition: bool, message: str) -> None:
    # Explicit exceptions keep the repository check active under python -O.
    if not condition:
        raise SkillPackageError(message)


def frontmatter(text: str, source: Path) -> dict[str, str]:
    lines = text.splitlines()
    require(bool(lines) and lines[0] == "---", f"{source}: missing YAML frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise SkillPackageError(f"{source}: unclosed YAML frontmatter") from exc
    values: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        require(bool(separator), f"{source}: invalid frontmatter line {line!r}")
        key = key.strip()
        require(key not in values, f"{source}: duplicate frontmatter key {key!r}")
        # ZoeOS package frontmatter uses single-line scalar fields.
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1].strip()
        values[key] = value
    require(bool("\n".join(lines[end + 1:]).strip()), f"{source}: empty instruction body")
    return values


def validate_packages(skills_root: Path) -> list[str]:
    """Check file pairs, including instruction-only and disabled packages."""
    skills_root = Path(skills_root)
    package_dirs = sorted(
        {p.parent for p in skills_root.glob("*/manifest.json")}
        | {p.parent for p in skills_root.glob("*/SKILL.md")}
    )
    require(bool(package_dirs), "no ZoeOS skill packages found")
    checked: list[str] = []
    owners: dict[str, Path] = {}
    for skill_dir in package_dirs:
        manifest_path = skill_dir / "manifest.json"
        instructions_path = skill_dir / "SKILL.md"
        require(manifest_path.is_file(), f"{skill_dir}: missing manifest.json")
        require(instructions_path.is_file(), f"{skill_dir}: missing SKILL.md")
        instructions = instructions_path.read_text(encoding="utf-8")
        require(bool(instructions.strip()), f"{instructions_path}: empty file")
        metadata = frontmatter(instructions, instructions_path)
        require(
            metadata.get("name") == skill_dir.name,
            f"{instructions_path}: name must match folder {skill_dir.name!r}",
        )
        require(
            bool(NAME_RE.fullmatch(metadata["name"])) and len(metadata["name"]) < 64,
            f"{instructions_path}: invalid name",
        )
        require(bool(metadata.get("description")), f"{instructions_path}: missing description")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SkillPackageError(f"{manifest_path}: invalid JSON") from exc
        require(isinstance(manifest, dict), f"{manifest_path}: manifest must be an object")
        skill_id = manifest.get("skill_id")
        require(
            isinstance(skill_id, str) and bool(SKILL_ID_RE.fullmatch(skill_id)),
            f"{manifest_path}: invalid or missing skill_id",
        )
        require(
            skill_id not in owners,
            f"{manifest_path}: duplicate skill_id {skill_id!r} (also in {owners.get(skill_id)})",
        )
        owners[skill_id] = manifest_path
        checked.append(skill_id)
    return checked


def main() -> None:
    checked = validate_packages(SKILLS_ROOT)
    print(json.dumps({"skill_package_layout": "pass", "skills": checked}, indent=2))


if __name__ == "__main__":
    main()
