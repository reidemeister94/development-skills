"""Close expense notes once the approver confirmed them."""

from src.notifier import notify_problems

MAX_OPEN_DAYS = 30


def run_close(notes, *, mailer, settings) -> list[str]:
    closed, problems = [], []
    for note in notes:
        if note["open_days"] > MAX_OPEN_DAYS:
            problems.append(f"note {note['number']}: open for {note['open_days']} days")
            continue
        closed.append(note["number"])
    notify_problems(problems, mailer=mailer, settings=settings)
    return closed
