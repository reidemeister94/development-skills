"""Verify what a user would install from each catalog and the release tag."""

import json
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_release_versions_agree():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    version = project["version"]
    package = next(p for p in lock["package"] if p["name"] == project["name"])
    assert package["version"] == version
    assert (ROOT / "VERSION").read_text().strip() == version
    assert (ROOT / "CHANGELOG.md").read_text().startswith(f"## {version} (")
    catalog = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())["plugins"][0]
    assert catalog["version"] == version
    for client in ("claude", "codex", "antigravity"):
        plugin = json.loads((ROOT / f".{client}-plugin/plugin.json").read_text())
        assert plugin["version"] == version
        assert plugin["name"] == project["name"] == catalog["name"]
        assert plugin["description"] == catalog["description"]


def test_catalogs_resolve_to_the_plugin():
    for path in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
        plugin = json.loads((ROOT / path).read_text())["plugins"][0]
        source = plugin["source"]
        relative = source["path"] if isinstance(source, dict) else source
        assert (ROOT / relative).resolve() == ROOT
        assert plugin["name"] == "development-skills"


def test_skill_discovery_and_guide():
    guide = (ROOT / "docs/GUIDE.md").read_text()
    for path in (ROOT / "skills").glob("*/SKILL.md"):
        frontmatter = yaml.safe_load(path.read_text().split("---", 2)[1])
        assert frontmatter["name"] == path.parent.name
        assert frontmatter["description"]
        assert f"| `{path.parent.name}` |" in guide
