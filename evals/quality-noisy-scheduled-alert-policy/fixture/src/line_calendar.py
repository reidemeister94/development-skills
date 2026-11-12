"""When a production line is running and when it is stopped.

The stoppage windows come from the maintenance calendar; a line inside a window is stopped and
produces nothing until the window ends.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def stoppages() -> list[dict[str, str]]:
    return json.loads((DATA / "line_stoppages.json").read_text())


def is_line_stopped(line_id: str, day: date) -> bool:
    """True when `line_id` sits inside a maintenance window on `day`."""
    for window in stoppages():
        if window["line"] != line_id:
            continue
        if date.fromisoformat(window["from"]) <= day <= date.fromisoformat(window["to"]):
            return True
    return False


def stoppage_reason(line_id: str, day: date) -> str | None:
    for window in stoppages():
        if window["line"] != line_id:
            continue
        if date.fromisoformat(window["from"]) <= day <= date.fromisoformat(window["to"]):
            return window["reason"]
    return None
