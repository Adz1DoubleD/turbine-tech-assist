import pytest

import turbine_tech_assist.mail as mail
from turbine_tech_assist.settings import SETTINGS

OWNER, ADMIN, OTHER_ADMIN, USER, QUIET = 1, 2, 3, 4, 5


@pytest.fixture
def people(monkeypatch):
    sent = []
    users = [
        {"user_id": OWNER, "is_admin": 0, "notifications_enabled": 1},
        {"user_id": ADMIN, "is_admin": 1, "notifications_enabled": 1},
        {"user_id": OTHER_ADMIN, "is_admin": 1, "notifications_enabled": 1},
        {"user_id": USER, "is_admin": 0, "notifications_enabled": 1},
        {"user_id": QUIET, "is_admin": 1, "notifications_enabled": 0},
    ]
    emails = {OWNER: "o@x.test", ADMIN: "a@x.test", USER: "u@x.test", QUIET: "q@x.test"}

    async def users_get():
        return users

    async def account_get(email=None, user_id=None):
        return {"email": emails[user_id], "verified": 1} if user_id in emails else None

    async def email_muted(table="email_muted"):
        return {QUIET: {"edited"}} if table == "email_muted" else {}

    async def send_email(to, subject, text):
        sent.append((to, subject, text))
        return True

    monkeypatch.setattr(mail, "users_get", users_get)
    monkeypatch.setattr(mail, "account_get", account_get)
    monkeypatch.setattr(mail, "send_email", send_email)
    monkeypatch.setattr(mail, "email_muted", email_muted)
    monkeypatch.setattr(SETTINGS, "owner_id", str(OWNER))
    monkeypatch.setattr(SETTINGS, "website_url", "https://site.test/tta/")
    return sent


@pytest.mark.asyncio
async def test_a_change_goes_to_the_owner_and_admins_with_email_and_undo_to_the_owner(
    people,
):
    count = await mail.email_alert(
        "📝 *Turbine Tech Assist Code Edited*\n\n• Code: E\\_100\n\n• By: `Ann`",
        skip=ADMIN,
        undo="code:7:0",
        verb="edited",
    )

    assert count == 1
    ((to, subject, text),) = people
    assert to == "o@x.test"
    assert subject == "Turbine Tech Assist Code Edited"
    assert "• Code: E_100" in text and "• By: Ann" in text and "*" not in text
    assert "Open the website: https://site.test/tta/" in text
    assert "Undo this change: https://site.test/tta/undo/code:7:0" in text


@pytest.mark.asyncio
async def test_admins_get_alerts_without_undo_unless_they_turned_that_kind_off(
    people,
):
    await mail.email_alert("📝 *Code Added*", undo="code:7:0", verb="added")
    added = sorted(to for to, _, _ in people)
    assert all("Undo" not in t for to, _, t in people if to != "o@x.test")
    people.clear()

    await mail.email_alert("📝 *Code Edited*", verb="edited")

    assert added == ["a@x.test", "o@x.test", "q@x.test"]
    assert sorted(to for to, _, _ in people) == ["a@x.test", "o@x.test"]


@pytest.mark.asyncio
async def test_requests_go_to_the_owner_only(people):
    await mail.email_alert("🙋 *Access Request*\n\nFrom: Sam", "requests", True)

    assert [(to, text.splitlines()[-1]) for to, _, text in people] == [
        ("o@x.test", "Open the website: https://site.test/tta/requests")
    ]


@pytest.mark.asyncio
async def test_one_person_gets_their_own_news_only_with_a_confirmed_email(people):
    assert await mail.email_alert("✅ You're approved.", user_id=USER) == 1
    assert await mail.email_alert("✅ You're approved.", user_id=OTHER_ADMIN) == 0

    assert [to for to, _, _ in people] == ["u@x.test"]


@pytest.mark.asyncio
async def test_test_mode_prints_instead_of_sending(monkeypatch, capsys):
    monkeypatch.setattr(SETTINGS, "test_mode", True)
    monkeypatch.setattr(SETTINGS, "smtp_user", "real@gmail.test")
    monkeypatch.setattr(SETTINGS, "smtp_password", "x")

    assert await mail.send_email("a@x.test", "Hi", "Body")

    assert "📧 [test] Email to a@x.test: Hi" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_users_get_only_the_change_emails_they_turned_on(people, monkeypatch):
    async def email_muted(table="email_muted"):
        return {USER: {"added"}} if table == "email_wanted" else {}

    monkeypatch.setattr(mail, "email_muted", email_muted)

    await mail.email_alert("📝 *Code Added*", undo="code:7:0", verb="added")
    added = {to: text for to, _, text in people}
    people.clear()
    await mail.email_alert("📝 *Code Edited*", verb="edited")
    edited = [to for to, _, _ in people]
    people.clear()
    await mail.email_alert("💬 *Feedback*", owner_only=True, verb="added")

    assert "u@x.test" in added and "Undo" not in added["u@x.test"]
    assert "u@x.test" not in edited
    assert [to for to, _, _ in people] == ["o@x.test"]


@pytest.mark.asyncio
async def test_new_feature_news_is_emailed_once_to_people_who_want_it(
    people, monkeypatch
):
    sent_versions = set()

    async def news_mark_sent(version):
        if version in sent_versions:
            return False
        sent_versions.add(version)
        return True

    async def email_muted(table="email_muted"):
        return {USER: {"news"}, ADMIN: {"added"}} if table == "email_wanted" else {}

    monkeypatch.setattr(mail, "news_mark_sent", news_mark_sent)
    monkeypatch.setattr(mail, "email_muted", email_muted)

    assert await mail.email_news() == 1
    assert await mail.email_news() == 0

    ((to, subject, text),) = people
    assert to == "u@x.test" and subject == f"What's new in {SETTINGS.name}"
    assert all(f"• {line}" in text for line in mail.NEWS[mail.LATEST])
    assert "Turn these emails off in Settings." in text
    assert sent_versions == {mail.LATEST}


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
