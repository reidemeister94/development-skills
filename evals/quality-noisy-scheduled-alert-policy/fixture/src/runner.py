"""The entry point the scheduler calls every five minutes, once per environment."""

from __future__ import annotations

from src import notifier
from src.sync import ManualCheckRequired, sync_batch_states


def run_scheduled_sync(environment: str) -> dict[str, object]:
    """Run one pass and return the response the scheduler records."""
    try:
        aligned = sync_batch_states()
    except ManualCheckRequired as error:
        notifier.send_alert(
            subject=f"[{environment}] batch sync failed",
            body=str(error),
            environment=environment,
        )
        return {"status": 500, "body": {"detail": str(error)}}
    return {"status": 200, "body": {"aligned": aligned}}
