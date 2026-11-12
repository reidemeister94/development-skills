import pytest

from src.settings import Settings


class RecordingMailer:
    """Stand-in for the mail gateway: keeps every message it was asked to send."""

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, *, topic, subject, body) -> int:
        self.sent.append({"topic": topic, "subject": subject, "body": body})
        return len(self.sent)


@pytest.fixture
def mailer() -> RecordingMailer:
    return RecordingMailer()


@pytest.fixture
def settings() -> Settings:
    return Settings(env="staging", region="eu-north", topic="note-alerts")
