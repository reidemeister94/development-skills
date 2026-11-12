from datetime import date

from src.capacity import daily_capacity
from src.line_calendar import is_line_stopped, stoppage_reason


def test_a_stopped_line_has_no_capacity():
    day = date(2026, 10, 1)
    assert is_line_stopped("L2", day) is True
    assert stoppage_reason("L2", day) == "press overhaul"
    assert daily_capacity("L2", day) == 0


def test_a_running_line_keeps_its_nominal_capacity():
    day = date(2026, 10, 1)
    assert is_line_stopped("L1", day) is False
    assert daily_capacity("L1", day) == 420
