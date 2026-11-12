"""Runtime settings shared by every expense-note flow."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    env: str
    region: str
    topic: str


def load_settings() -> Settings:
    return Settings(
        env=os.environ.get("APP_ENV", "staging"),
        region=os.environ.get("APP_REGION", "eu-north"),
        topic=os.environ.get("ALERT_TOPIC", "note-alerts"),
    )
