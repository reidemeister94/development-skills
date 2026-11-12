from src.flows.close_notes import run_close
from src.flows.import_notes import run_import
from src.flows.match_notes import run_match


def test_import_keeps_the_rows_with_a_approver(mailer, settings):
    rows = [{"number": "N1", "approver": "anna"}, {"number": "N2", "approver": ""}]
    assert run_import(rows, mailer=mailer, settings=settings) == ["N1"]
    assert len(mailer.sent) == 1


def test_match_reports_the_notes_without_an_order(mailer, settings):
    notes = [{"number": "N3", "order": "O9"}]
    assert run_match(notes, [{"number": "O1"}], mailer=mailer, settings=settings) == []
    assert len(mailer.sent) == 1


def test_close_leaves_the_stale_notes_open(mailer, settings):
    notes = [{"number": "N4", "open_days": 44}, {"number": "N5", "open_days": 2}]
    assert run_close(notes, mailer=mailer, settings=settings) == ["N5"]
    assert len(mailer.sent) == 1
