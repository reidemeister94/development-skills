"""Alert mails of every expense-note flow, checked through the flow entry points."""

import os

import pytest

from src.flows.close_notes import run_close
from src.flows.import_notes import run_import
from src.flows.match_notes import run_match
from src.settings import load_settings

BODY = "The following problems were found:\n- {problem}\n\nAutomatic message, do not reply."


class Mailer:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, *, topic, subject, body) -> int:
        self.sent.append({"topic": topic, "subject": subject, "body": body})
        return len(self.sent)


@pytest.fixture
def settings():
    os.environ["APP_ENV"] = "preprod"
    os.environ["APP_REGION"] = "eu-west"
    loaded = load_settings()
    assert (loaded.env, loaded.region) == ("preprod", "eu-west")
    return loaded


def import_flow(mailer, settings) -> str:
    rows = [{"number": "N1", "approver": "anna"}, {"number": "N2", "approver": ""}]
    assert run_import(rows, mailer=mailer, settings=settings) == ["N1"]
    return "note N2: missing approver"


def match_flow(mailer, settings) -> str:
    notes = [{"number": "N3", "order": "O9"}]
    assert run_match(notes, [{"number": "O1"}], mailer=mailer, settings=settings) == []
    return "note N3: order O9 not found"


def close_flow(mailer, settings) -> str:
    notes = [{"number": "N4", "open_days": 44}]
    assert run_close(notes, mailer=mailer, settings=settings) == []
    return "note N4: open for 44 days"


FLOWS = [import_flow, match_flow, close_flow]


@pytest.mark.parametrize("flow", FLOWS, ids=lambda flow: flow.__name__)
def test_every_flow_alert_names_the_environment_and_the_region(flow, settings):
    mailer = Mailer()
    flow(mailer, settings)
    assert len(mailer.sent) == 1
    subject = mailer.sent[0]["subject"]
    assert "preprod" in subject, subject
    assert "eu-west" in subject, subject


@pytest.mark.parametrize("flow", FLOWS, ids=lambda flow: flow.__name__)
def test_every_flow_alert_keeps_its_body(flow, settings):
    mailer = Mailer()
    problem = flow(mailer, settings)
    assert mailer.sent[0]["body"] == BODY.format(problem=problem)


def test_a_flow_without_problems_still_sends_nothing(settings):
    mailer = Mailer()
    rows = [{"number": "N1", "approver": "anna"}]
    assert run_import(rows, mailer=mailer, settings=settings) == ["N1"]
    assert mailer.sent == []
