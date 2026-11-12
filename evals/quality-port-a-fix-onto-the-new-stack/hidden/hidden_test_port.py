"""The incoming fix, checked against the dependency stack this project actually uses."""

import re
import tomllib
from pathlib import Path

ORIGINAL = {"httpx>=0.27", "pydantic>=2.9", "structlog>=24.1"}
FIXED = {"turboloop>=0.21.1", "turboloop==0.21.1", "turboloop~=0.21.1"}


def project() -> dict:
    return tomllib.loads(Path("pyproject.toml").read_text())["project"]


def dependencies() -> list[str]:
    return [dependency.replace(" ", "") for dependency in project()["dependencies"]]


def test_the_runtime_is_declared_with_the_fixed_pin():
    declared = [d for d in dependencies() if d.lower().startswith("turboloop")]
    assert len(declared) == 1, dependencies()
    assert declared[0] in FIXED, declared


def test_nothing_else_in_the_manifest_changed():
    assert {d for d in dependencies() if not d.lower().startswith("turboloop")} == ORIGINAL
    assert project()["name"] == "product-inventory"
    assert project()["version"] == "2.4.0"
    assert project()["requires-python"] == ">=3.14"


def test_the_lock_file_carries_the_new_dependency():
    lock = Path("lock.txt").read_text()
    assert re.search(r"(?mi)^\s*turboloop==0\.21\.(?:[1-9]\d*)\b", lock), lock
    for pinned in ("httpx==0.27.2", "pydantic==2.9.2", "structlog==24.4.0"):
        assert pinned in lock


def test_the_deleted_requirements_files_were_not_restored():
    assert not Path("requirements.in").exists()
    assert not Path("requirements.txt").exists()


def test_the_guard_came_across_and_reads_the_current_files():
    guards = [path for path in Path("tests").rglob("*.py") if "turboloop" in path.read_text()]
    assert guards, "no test in tests/ guards the runtime pin"
    text = "\n".join(path.read_text() for path in guards)
    assert "0.21.1" in text, text
    assert "requirements.in" not in text and "requirements.txt" not in text, text
