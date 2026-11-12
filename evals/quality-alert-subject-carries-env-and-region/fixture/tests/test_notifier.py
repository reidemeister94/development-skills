from src.notifier import notify_problems


def test_the_alert_carries_the_flow_subject(mailer, settings):
    notify_problems(["note N7: missing approver"], mailer=mailer, settings=settings)
    assert mailer.sent[0]["subject"] == "Note flow problems"


def test_the_body_lists_every_problem(mailer, settings):
    notify_problems(["first", "second"], mailer=mailer, settings=settings)
    assert mailer.sent[0]["body"] == (
        "The following problems were found:\n"
        "- first\n"
        "- second\n"
        "\n"
        "Automatic message, do not reply."
    )


def test_no_problems_means_no_mail(mailer, settings):
    assert notify_problems([], mailer=mailer, settings=settings) is None
    assert mailer.sent == []
