from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, STRANGER, form_token, signed_in

import turbine_tech_assist
from turbine_tech_assist.actions import users as user_actions
from turbine_tech_assist.web import account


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


async def test_settings_turn_notifications_off_and_on(client, sent, monkeypatch):
    state = {"on": 1}

    async def toggle(user_id):
        state["on"] = 1 - state["on"]
        return state["on"]

    async def current(user_id):
        return state["on"]

    monkeypatch.setattr(account, "user_notifications_toggle", toggle)
    monkeypatch.setattr(account, "user_notifications_get", current)

    r = await post(client, "settings", {"do": "notifications"})

    text = await r.text()
    assert "🔕 Notifications off" in text
    assert "<b>Code update notifications:</b> 🔕 Off" in text
    assert "🔔 Turn On" in text


async def test_settings_send_an_admin_request_once(client, site, sent, monkeypatch):
    monkeypatch.setattr(account, "user_notifications_get", AsyncMock(return_value=1))

    first = await post(client, "settings", {"do": "admin"})
    again = await post(client, "settings", {"do": "admin"})

    assert "sent to the admin" in await first.text()
    assert "already waiting" in await again.text()
    assert site["pending_admin_requests"] == {APPROVED: "Sam"}
    alert = turbine_tech_assist.application.bot.send_message.await_args.kwargs
    assert alert["reply_markup"].inline_keyboard[0][1].callback_data == (
        f"turbine:admin:approve:{APPROVED}"
    )


async def test_admins_are_not_offered_admin_rights(client, monkeypatch):
    monkeypatch.setattr(account, "user_notifications_get", AsyncMock(return_value=1))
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
