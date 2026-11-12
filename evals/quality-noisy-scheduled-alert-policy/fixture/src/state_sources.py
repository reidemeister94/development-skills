"""The two places a batch state can be read from.

`planner_states` is what the planning tables hold; `register_states` is what the line register
reports back. In a healthy week the two agree.
"""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def planner_states() -> dict[str, str]:
    """Batch code -> state, as planned."""
    return json.loads((DATA / "planner_states.json").read_text())


def register_states() -> dict[str, str]:
    """Batch code -> state, as the line register reports it."""
    return json.loads((DATA / "register_states.json").read_text())


def batch_line(code: str) -> str:
    """The production line a batch runs on."""
    return json.loads((DATA / "batch_lines.json").read_text())[code]
