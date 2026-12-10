from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, STRANGER, form_token, signed_in

from turbine_tech_assist.actions import users as user_actions


@pytest.fixture
def sent(monkeypatch, site):
    notes = AsyncMock()
    monkeypatch.setattr(user_actions, "send_notification_turbine_tech_assist", notes)
    monkeypatch.setattr(user_actions, "request_add", AsyncMock())
    notes.emails = AsyncMock()
    monkeypatch.setattr(user_actions, "email_alert", notes.emails)
    return notes


async def post(client, path, data, user_id=APPROVED):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers) if user_id != STRANGER else None
    if token is None:
        page = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
        token = page.split("name='csrf' value='")[1].split("'")[0]
    return await client.post(
        f"/turbine-tech-assist/{path}", data={"csrf": token, **data}, headers=headers
    )


async def test_feedback_goes_to_the_admins(client, sent):
    r = await post(client, "feedback", {"message": "  Manual is missing  "})

    assert r.url.path == "/turbine-tech-assist/"
    assert "</svg>Thanks, sent to the admins." in await r.text()
    args, kwargs = sent.await_args
    assert args[0].id == APPROVED
    assert args[1] == "feedback"
    assert kwargs["message"] == "Manual is missing"


async def test_empty_feedback_is_not_sent(client, sent):
    r = await post(client, "feedback", {"message": "   "})

    assert r.url.path == "/turbine-tech-assist/feedback"
    assert "Nothing was sent" in await r.text()
    sent.assert_not_awaited()


async def test_admins_turn_each_kind_of_email_off_and_on(client, accounts):
    owner = 9999
    page = await (
        await client.get(
            "/turbine-tech-assist/settings", headers=await signed_in(client, owner)
        )
    ).text()
    assert "Email me when something is…" in page
    assert page.count("Turn Off") == 3 and page.count("Turn On") == 1

    r = await post(client, "settings", {"do": "edited"}, owner)
    text = await r.text()

    assert "Emails when something is edited: off" in text
    assert accounts.choices == {owner: {"added", "deleted"}}
    assert text.count("Turn Off") == 2 and text.count("Turn On") == 2

    r = await post(client, "settings", {"do": "edited"}, owner)
    assert "Emails when something is edited: on" in await r.text()
    assert accounts.choices == {owner: {"added", "edited", "deleted"}}


async def test_users_turn_on_the_emails_they_want(client, accounts):
    page = await (
        await client.get(
            "/turbine-tech-assist/settings", headers=await signed_in(client)
        )
    ).text()
    assert "Email me when something is…" in page and "New features" in page
    assert page.count("Turn On") == 4 and "Turn Off" not in page

    r = await post(client, "settings", {"do": "added"})
    assert "Emails when something is added: on" in await r.text()
    r = await post(client, "settings", {"do": "news"})
    text = await r.text()

    assert "New feature emails: on" in text
    assert accounts.choices == {APPROVED: {"added", "news"}}
    assert text.count("Turn Off") == 2 and text.count("Turn On") == 2

    r = await post(client, "settings", {"do": "news"})
    assert "New feature emails: off" in await r.text()
    assert accounts.choices == {APPROVED: {"added"}}


async def test_an_unknown_setting_is_refused(client):
    r = await post(client, "settings", {"do": "everything"})

    assert r.status == 400


async def test_settings_send_an_admin_request_once(client, site, sent):
    first = await post(client, "settings", {"do": "admin"})
    again = await post(client, "settings", {"do": "admin"})

    assert "sent to the owner" in await first.text()
    assert "already waiting" in await again.text()
    assert site.requests["admin"] == {APPROVED: "Sam"}
    assert sent.emails.await_count == 1
    email = sent.emails.await_args
    assert email.args[0].startswith("Admin request from Sam\n")
    assert email.kwargs == {"path": "admin", "owner_only": True}


async def test_admins_are_not_offered_admin_rights(client):
    headers = await signed_in(client, 9999)

    text = await (
        await client.get("/turbine-tech-assist/settings", headers=headers)
    ).text()

    assert "Request Admin" not in text


async def test_someone_not_approved_can_ask_for_access(client, site, sent):
    r = await post(client, "request-access", {}, STRANGER)

    assert "sent to the owner" in await r.text()
    assert site.requests["access"] == {STRANGER: "Sam"}
    assert sent.emails.await_args.args[0].startswith("Access request from Sam")


async def test_someone_not_approved_can_do_nothing_else(client, sent):
    r = await post(client, "feedback", {"message": "hi"}, STRANGER)

    assert r.status == 403
    sent.assert_not_awaited()


async def test_settings_show_your_name_but_not_to_change(client, accounts):
    accounts.store[APPROVED] = {
        "user_id": APPROVED,
        "email": "sam@example.com",
        "name": "Sam Smith",
        "password_hash": "x",
        "verified": 1,
        "failed_logins": 0,
    }

    text = await (
        await client.get(
            "/turbine-tech-assist/settings", headers=await signed_in(client)
        )
    ).text()

    assert "<b>Name:</b> Sam Smith" in text
    assert "Only the owner can change names." in text
    assert "name='name'" not in text
