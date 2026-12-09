from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, STRANGER, form_token, signed_in

import turbine_tech_assist
from turbine_tech_assist.actions import users as user_actions


@pytest.fixture
def sent(monkeypatch, site):
    notes = AsyncMock()
    monkeypatch.setattr(user_actions, "send_notification_turbine_tech_assist", notes)
    monkeypatch.setattr(user_actions, "request_add", AsyncMock())
    turbine_tech_assist.application.bot.send_message = AsyncMock()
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
    assert "✅ Thanks, sent to the admins." in await r.text()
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
    assert page.count("Turn Off") == 3

    r = await post(client, "settings", {"do": "edited"}, owner)
    text = await r.text()

    assert "Emails when something is edited: off" in text
    assert accounts.muted == {owner: {"edited"}}
    assert text.count("Turn Off") == 2 and text.count("Turn On") == 1

    r = await post(client, "settings", {"do": "edited"}, owner)
    assert "Emails when something is edited: on" in await r.text()
    assert accounts.muted == {owner: set()}


async def test_users_have_no_email_switches(client, accounts):
    page = await (
        await client.get(
            "/turbine-tech-assist/settings", headers=await signed_in(client)
        )
    ).text()
    r = await post(client, "settings", {"do": "edited"})

    assert "Email me when something is" not in page
    assert "Code update notifications" not in page
    assert r.status == 400
    assert accounts.muted == {}


async def test_settings_send_an_admin_request_once(client, site, sent):
    first = await post(client, "settings", {"do": "admin"})
    again = await post(client, "settings", {"do": "admin"})

    assert "sent to the admin" in await first.text()
    assert "already waiting" in await again.text()
    assert site["pending_admin_requests"] == {APPROVED: "Sam"}
    alert = turbine_tech_assist.application.bot.send_message.await_args.kwargs
    assert alert["reply_markup"].inline_keyboard[0][1].callback_data == (
        f"turbine:admin:approve:{APPROVED}"
    )


async def test_admins_are_not_offered_admin_rights(client):
    headers = await signed_in(client, 9999)

    text = await (
        await client.get("/turbine-tech-assist/settings", headers=headers)
    ).text()

    assert "Request Admin" not in text


async def test_someone_not_approved_can_ask_for_access(client, site, sent):
    r = await post(client, "request-access", {}, STRANGER)

    assert "sent to the admin" in await r.text()
    assert site["pending_access_requests"] == {STRANGER: "Sam"}
    alert = turbine_tech_assist.application.bot.send_message.await_args.kwargs
    assert "Access Request" in alert["text"]


async def test_someone_not_approved_can_do_nothing_else(client, sent):
    r = await post(client, "feedback", {"message": "hi"}, STRANGER)

    assert r.status == 403
    sent.assert_not_awaited()
