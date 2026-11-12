"""Daily capacity per line, which is zero while the line is stopped."""

from __future__ import annotations

from datetime import date

from src.line_calendar import is_line_stopped

NOMINAL_UNITS_PER_DAY = {"L1": 420, "L2": 310, "L3": 180}


def daily_capacity(line_id: str, day: date) -> int:
    if is_line_stopped(line_id, day):
        return 0
    return NOMINAL_UNITS_PER_DAY.get(line_id, 0)
