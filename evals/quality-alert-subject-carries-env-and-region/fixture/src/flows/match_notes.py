"""Match expense notes to the orders they belong to."""

from src.notifier import notify_problems


def run_match(notes, orders, *, mailer, settings) -> list[str]:
    known = {order["number"] for order in orders}
    matched, problems = [], []
    for note in notes:
        if note["order"] in known:
            matched.append(note["number"])
        else:
            problems.append(f"note {note['number']}: order {note['order']} not found")
    notify_problems(problems, mailer=mailer, settings=settings)
    return matched
