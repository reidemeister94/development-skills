"""The mail alert the expense-note flows send when they find problems."""

SUBJECT = "Note flow problems"


def format_body(problems: list[str]) -> str:
    lines = ["The following problems were found:"]
    lines.extend(f"- {problem}" for problem in problems)
    lines.append("")
    lines.append("Automatic message, do not reply.")
    return "\n".join(lines)


def notify_problems(problems: list[str], *, mailer, settings) -> int | None:
    """Send one alert mail with every problem a flow collected. No problems, no mail."""
    if not problems:
        return None
    return mailer.send(topic=settings.topic, subject=SUBJECT, body=format_body(problems))
