import smtplib
from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist.mail as mail
from turbine_tech_assist.settings import SETTINGS

OWNER, ADMIN, OTHER_ADMIN, USER, QUIET = 1, 2, 3, 4, 5


@pytest.fixture
def people(monkeypatch):
    sent = []
    emails = {OWNER: "o@x.test", USER: "u@x.test"}

    async def account_get(email=None, user_id=None):
        return (
            {"email": emails[user_id], "verified": int(user_id != QUIET)}
            if user_id in emails or user_id == QUIET
            else None
        )

    async def send_email(to, subject, text):
        sent.append((to, subject, text))
        return True

    monkeypatch.setattr(mail, "account_get", account_get)
    monkeypatch.setattr(mail, "send_email", send_email)
    monkeypatch.setattr(SETTINGS, "owner_id", str(OWNER))
    monkeypatch.setattr(SETTINGS, "website_url", "https://site.test/tta/")
    emails[QUIET] = "q@x.test"
    return sent


@pytest.mark.asyncio
async def test_the_owner_is_never_emailed(people, monkeypatch):
    monkeypatch.setattr(mail, "push_to", AsyncMock())

    sent = await mail.email_alert("Access request from Sam\n\nSam asked.", "admin")

    assert sent is False and people == []


@pytest.mark.asyncio
async def test_one_person_gets_their_own_news_only_with_a_confirmed_email(people):
    assert await mail.email_alert("✅ You're approved.", user_id=USER) is True
    assert await mail.email_alert("You're approved.", user_id=QUIET) is False
    assert await mail.email_alert("You're approved.", user_id=ADMIN) is False

    assert people == [
        (
            "u@x.test",
            "You're approved.",
            "You're approved.\n\nOpen the website: https://site.test/tta/",
        )
    ]


@pytest.mark.asyncio
async def test_test_mode_prints_instead_of_sending(monkeypatch, capsys):
    monkeypatch.setattr(SETTINGS, "test_mode", True)
    monkeypatch.setattr(SETTINGS, "smtp_user", "real@gmail.test")
    monkeypatch.setattr(SETTINGS, "smtp_password", "x")

    assert await mail.send_email("a@x.test", "Hi", "Body")

    assert "📧 [test] Email to a@x.test: Hi" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_emails_come_from_smtp_from_when_it_is_set(monkeypatch):
    sent = []

    class SMTP:
        def __init__(self, host, port, timeout):
            sent.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            pass

        def close(self):
            pass

        def login(self, user, password):
            sent.append(user)

        def send_message(self, message):
            sent.append(message["From"])

    monkeypatch.setattr(mail.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(SETTINGS, "test_mode", False)
    monkeypatch.setattr(SETTINGS, "name", "Site")
    monkeypatch.setattr(SETTINGS, "smtp_user", "login-123")
    monkeypatch.setattr(SETTINGS, "smtp_password", "key")
    monkeypatch.setattr(SETTINGS, "smtp_host", "smtp.service.test")
    monkeypatch.setattr(SETTINGS, "smtp_from", "alerts@example.com")

    assert await mail.send_email("a@x.test", "Hi", "Hello")
    monkeypatch.setattr(SETTINGS, "smtp_from", None)
    monkeypatch.setattr(SETTINGS, "smtp_user", "me@gmail.test")
    assert await mail.send_email("a@x.test", "Hi", "Hello")

    assert sent[:3] == [
        ("smtp.service.test", 587),
        "login-123",
        "Site <alerts@example.com>",
    ]
    assert sent[5] == "Site <me@gmail.test>"


@pytest.mark.asyncio
async def test_a_refused_login_reaches_sentry_as_the_real_error(monkeypatch):
    import smtplib

    closed, reported = [], []

    class SMTP:
        def __init__(self, host, port, timeout):
            pass

        def starttls(self):
            pass

        def login(self, user, password):
            raise smtplib.SMTPAuthenticationError(
                535, b"Username and Password not accepted"
            )

        def quit(self):
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

        def close(self):
            closed.append(True)

    monkeypatch.setattr(mail.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(mail.sentry_sdk, "capture_exception", reported.append)
    monkeypatch.setattr(SETTINGS, "test_mode", False)
    monkeypatch.setattr(SETTINGS, "smtp_user", "me@gmail.test")
    monkeypatch.setattr(SETTINGS, "smtp_password", "wrong")

    assert await mail.send_email("a@x.test", "Hi", "Hello") is False

    ((error,),) = [reported]
    assert isinstance(error, smtplib.SMTPAuthenticationError)
    assert closed == [True]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error,reported",
    [
        (TimeoutError("timed out"), False),
        (ConnectionRefusedError(), False),
        (smtplib.SMTPServerDisconnected("Connection unexpectedly closed"), False),
        (TypeError("not a message"), True),
    ],
)
async def test_an_email_server_hiccup_is_a_warning_and_our_mistakes_reach_sentry(
    monkeypatch, caplog, error, reported
):
    class SMTP:
        def __init__(self, host, port, timeout):
            raise error

    captured = []
    monkeypatch.setattr(mail.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(mail.sentry_sdk, "capture_exception", captured.append)
    monkeypatch.setattr(SETTINGS, "test_mode", False)
    monkeypatch.setattr(SETTINGS, "smtp_user", "me@gmail.test")
    monkeypatch.setattr(SETTINGS, "smtp_password", "key")

    assert await mail.send_email("a@x.test", "Hi", "Hello") is False

    warned = [r for r in caplog.records if r.levelname == "WARNING"]
    assert captured == ([error] if reported else [])
    assert len(warned) == (0 if reported else 1)


@pytest.mark.asyncio
async def test_links_in_emails_are_clickable(monkeypatch):
    messages = []

    class SMTP:
        def __init__(self, host, port, timeout):
            pass

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, message):
            messages.append(message)

        def close(self):
            pass

    monkeypatch.setattr(mail.smtplib, "SMTP", SMTP)
    monkeypatch.setattr(SETTINGS, "test_mode", False)
    monkeypatch.setattr(SETTINGS, "smtp_user", "me@gmail.test")
    monkeypatch.setattr(SETTINGS, "smtp_password", "key")
    text = (
        "Hi <Sam>,\nRead this.\n\nCreate your account: "
        "http://192.0.2.1:8765/signup?invite=1.2&email=a%40b\n\n"
        "• One\n• Two\n\nBy: Ann\nSee http://192.0.2.1/x"
    )

    assert await mail.send_email("a@x.test", "Hi", text)

    (message,) = messages
    plain = message.get_body(("plain",)).get_content()
    page = message.get_body(("html",)).get_content()
    assert "http://192.0.2.1:8765/signup?invite=1.2&email=a%40b" in plain
    assert "<a href='http://192.0.2.1:8765/signup?invite=1.2&amp;email=a%40b'" in page
    assert ">Create your account</a>" in page
    assert "Hi &lt;Sam&gt;,<br>Read this." in page
    assert "<li style='margin:4px 0'>One</li>" in page
    assert "<strong>By:</strong> Ann" in page
    assert "<a href='http://192.0.2.1/x'" in page


@pytest.mark.asyncio
async def test_the_owners_alerts_also_go_to_their_phone(people, monkeypatch):
    pushed = []

    async def push_to(key, user_ids, text, url):
        pushed.append((key, user_ids, text, url))

    monkeypatch.setattr(mail, "push_to", push_to)

    await mail.email_alert("Access request from Sam\n\nSam asked.", "admin")
    await mail.email_alert("You're approved.", user_id=USER)

    assert pushed == [(None, [OWNER], "Access request from Sam\n\nSam asked.", "admin")]
