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

    async def email_muted():
        return {QUIET: {"edited"}}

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
