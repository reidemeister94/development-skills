"""Import expense notes from the approval feed."""

from src.notifier import notify_problems


def run_import(rows, *, mailer, settings) -> list[str]:
    imported, problems = [], []
    for row in rows:
        if not row.get("approver"):
            problems.append(f"note {row['number']}: missing approver")
            continue
        imported.append(row["number"])
    notify_problems(problems, mailer=mailer, settings=settings)
    return imported
