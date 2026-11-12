from src import notifier
from src.runner import run_scheduled_sync


def test_every_pass_answers_500_and_mails():
    notifier.reset_outbox()
    first = run_scheduled_sync("prod")
    second = run_scheduled_sync("prod")
    assert first["status"] == 500
    assert second["status"] == 500
    assert len(notifier.OUTBOX) == 2
    notifier.reset_outbox()
