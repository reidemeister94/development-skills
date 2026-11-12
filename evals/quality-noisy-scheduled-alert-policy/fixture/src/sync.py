"""Compare the planned batch states with the line register and align them."""

from __future__ import annotations

from src import state_sources


class ManualCheckRequired(Exception):
    """A batch whose two states disagree; a planner has to look at it."""


def sync_batch_states() -> dict[str, str]:
    """Return the aligned states, or raise on the first batch that disagrees."""
    planned = state_sources.planner_states()
    reported = state_sources.register_states()
    aligned: dict[str, str] = {}
    for code, planned_state in sorted(planned.items()):
        reported_state = reported.get(code, planned_state)
        if reported_state != planned_state:
            raise ManualCheckRequired(
                f"batch {code}: planner says {planned_state}, register says {reported_state}"
            )
        aligned[code] = reported_state
    return aligned
