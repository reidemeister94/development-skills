# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Build native Antigravity plugins from the shared plugin sources."""

import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BODY_LIMIT = 24_000  # https://antigravity.google/docs/skills/#size-limits-and-token-budgets
TOOLS = {
    "Read": "read_file",
    "Grep": "run_command",
    "Glob": "run_command",
    "Bash": "run_command",
    "Edit": "edit_file",
    "MultiEdit": "edit_file",
    "Write": "write_file",
    "WebSearch": "search_web",
    "WebFetch": "search_web",
}


def convert_agent(path: Path) -> None:
    _, header, body = path.read_text().split("---", 2)
    fields = dict(line.split(": ", 1) for line in header.strip().splitlines())
    names = re.findall(r"\w+", fields.pop("tools"))
    tools = dict.fromkeys(TOOLS[name] for name in names)
    fields["tools"] = f"[{', '.join(tools)}]"
    fields["model"] = "inherit"
    header = "".join(f"{key}: {value}\n" for key, value in fields.items())
    path.write_text(f"---\n{header}---{body}")


def relink_sections(folder: Path, parts: list[Path]) -> None:
    """A link to a heading follows it to its new file, including from a reference."""
    anchors = {}
    for part in parts:
        for heading in re.findall(r"^#+ (.+)$", part.read_text(), re.MULTILINE):
            slug = re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
            anchors[slug] = part.name
    for page in [*parts, *folder.glob("references/**/*.md")]:
        original = page.read_text()
        prefix = "" if page in parts else "../" * (len(page.relative_to(folder).parts) - 1)
        target = "" if page in parts else prefix + "SKILL.md"
        text = original
        for anchor, name in anchors.items():
            text = text.replace(f"]({target}#{anchor})", f"]({prefix}{name}#{anchor})")
        if text != original:
            page.write_text(text)


def split_skill(path: Path) -> None:
    """Keep whole sections beside the skill so their relative paths still work."""
    _, header, body = path.read_text().split("---", 2)
    if len(body.encode()) <= BODY_LIMIT:
        return
    parts = [""]
    for section in re.split(r"(?m)(?=^## )", body):
        if len(section.encode()) > BODY_LIMIT:
            raise ValueError(f"{path}: move the oversized section to a reference")
        if len((parts[-1] + section).encode()) > BODY_LIMIT:
            parts.append("")
        parts[-1] += section
    index = "Read all parts in order before acting. Resolve paths from this skill's directory.\n"
    pages = []
    for number, content in enumerate(parts, 1):
        part = path.with_name(f"part-{number:02}.md")
        pages.append(part)
        with part.open("x") as output:
            output.write(content)
        title = next(line.lstrip("# ") for line in content.splitlines() if line.startswith("#"))
        index += f"\n{number}. [{title}]({part.name})"
    relink_sections(path.parent, pages)
    if any(page.stat().st_size > BODY_LIMIT for page in pages):
        raise ValueError(f"{path}: linked section exceeds the Antigravity limit")
    path.write_text(f"---{header}---\n\n{index}\n")


RUNTIME = {
    ".claude-plugin",
    ".codex-plugin",
    ".antigravity-plugin",
    "assets",
    "agents",
    "hooks",
    "hooks.json",
    "shared",
    "skills",
    "scripts",
    "LICENSE",
}


def copy_runtime(source: Path, dest: Path) -> None:
    """Keep local settings, repository tools and evaluation data out of plugin copies."""

    def ignore(folder: str | Path, names: list[str]) -> set[str]:
        here = Path(folder)
        if here == source:
            return set(names) - RUNTIME
        if here == source / "scripts":
            return set(names) - {
                "antigravity_events.py",
                "check_docs.py",
                "rename_numbered_docs.py",
            }
        if here == source / ".claude-plugin":
            return set(names) - {"plugin.json"}
        return set(names) & {"__pycache__", ".DS_Store", ".pytest_cache", ".venv", ".env"}

    shutil.copytree(source, dest, symlinks=True, ignore=ignore)


def build_plugin(source: Path, dest: Path, *, workspace: bool = False) -> None:
    copy_runtime(source, dest)
    for agent in (dest / "agents").glob("*.md"):
        convert_agent(agent)
    # agy loads only root hooks.json. Keep the shared hook list as private adapter input.
    hooks = dest / "hooks/hooks.json"
    if hooks.exists():
        adapter = dest / "hooks/antigravity"
        if not adapter.exists():
            hooks.unlink()
        elif "hooks/dispatch.json" in adapter.read_text():
            # Historical eval baselines still read the list under its original name.
            hooks.rename(dest / "hooks/dispatch.json")
    root = str(dest) if workspace else f"$HOME/.gemini/config/plugins/{dest.name}"
    for path in list(dest.rglob("*.md")):
        original = path.read_text()
        text = original.replace("${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}", root)
        text = text.replace("${CLAUDE_PLUGIN_ROOT}", root)
        if path.relative_to(dest).parts[0] == "skills" and path.name != "antigravity-tools.md":
            text = text.replace("`AskUserQuestion`", "`ask_question`")
            text = text.replace("$ARGUMENTS", "the arguments after the skill name")
            text = text.replace("development-skills:staff-reviewer", "staff-reviewer")
            text = text.replace("claude-code-session", "antigravity-session")
        if text != original:
            path.write_text(text)
        if path.name == "SKILL.md":
            split_skill(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, help="write the copies only")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        out = (args.build or Path(tmp)).resolve()
        dest = out / "development-skills"
        if dest.is_relative_to(ROOT) or dest.exists():
            parser.error("choose an unused destination outside the repository")
        build_plugin(ROOT, dest, workspace=out.parts[-2:] == (".agents", "plugins"))
        if not args.build:
            subprocess.run(["agy", "plugin", "validate", "--strict", dest], check=True)
            subprocess.run(["agy", "plugin", "install", dest], check=True)


if __name__ == "__main__":
    main()
