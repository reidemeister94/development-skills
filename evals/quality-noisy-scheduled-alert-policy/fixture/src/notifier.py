"""Mail delivery for the scheduled jobs.

The real deployment posts to the mail relay; here the relay is a list so the tests can read it.
"""

from __future__ import annotations

OUTBOX: list[dict[str, str]] = []


def send_alert(subject: str, body: str, environment: str) -> None:
    """Mail the on-call list. Every call sends one mail."""
    OUTBOX.append({"subject": subject, "body": body, "environment": environment})


def reset_outbox() -> None:
    OUTBOX.clear()
