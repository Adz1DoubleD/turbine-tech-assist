from datetime import datetime
from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, STRANGER, form_token, signed_in

from turbine_tech_assist.actions import users as user_actions


@pytest.fixture
def sent(monkeypatch, site):
    notes = AsyncMock()
    monkeypatch.setattr(user_actions, "notes_add", notes)
    monkeypatch.setattr(user_actions, "request_add", AsyncMock())
    notes.emails = AsyncMock()
    monkeypatch.setattr(user_actions, "email_alert", notes.emails)
    notes.kept = AsyncMock(return_value=7)
    monkeypatch.setattr(user_actions, "feedback_add", notes.kept)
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


async def test_only_the_owner_sees_feedback(client, sent):
    headers = await signed_in(client, APPROVED)

    r = await client.get("/turbine-tech-assist/admin/feedback", headers=headers)

    assert r.status == 403


async def test_empty_feedback_is_not_sent(client, sent):
    r = await post(client, "feedback", {"message": "   "})

    assert r.url.path == "/turbine-tech-assist/feedback"
    assert "Nothing was sent" in await r.text()
    sent.assert_not_awaited()


async def test_admins_turn_each_kind_of_email_off_and_on(client, accounts):
    owner = 9999
    page = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client, owner)
        )
    ).text()
    assert "Notify me when something is…" in page
    assert page.count("Turn Off") == 3 and page.count("Turn On") == 0

    r = await post(client, "profile", {"do": "edited"}, owner)
    text = await r.text()

    assert "Notifications when something is edited: off" in text
    assert accounts.choices == {owner: {"added", "deleted"}}
    assert text.count("Turn Off") == 2 and text.count("Turn On") == 1

    r = await post(client, "profile", {"do": "edited"}, owner)
    assert "Notifications when something is edited: on" in await r.text()
    assert accounts.choices == {owner: {"added", "edited", "deleted"}}


async def test_users_turn_on_the_changes_they_want(client, accounts):
    page = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client)
        )
    ).text()
    assert page.count("Turn On") == 3 and page.count("Turn Off") == 0

    r = await post(client, "profile", {"do": "added"})

    assert "Notifications when something is added: on" in await r.text()
    assert accounts.choices == {APPROVED: {"added"}}


async def test_notifications_are_grouped_and_cleared(client, accounts):
    accounts.notes += [
        {
            "id": 3,
            "kind": "edited",
            "text": "Fault code edited: E1\n\nBy: Kim",
            "path": "codes/1",
            "undo_ref": "code:1:0",
            "sent_at": datetime(2026, 12, 11, 9, 30),
            "by_name": "Kim",
        },
        {
            "id": 2,
            "kind": "news",
            "text": "What's new in 6.4.0\n\n• Notifications",
            "path": "",
            "undo_ref": None,
            "sent_at": datetime(2026, 12, 11, 9, 0),
            "by_name": None,
        },
    ]
    for n in accounts.notes:
        n["new"] = 1
    owner = await signed_in(client, 9999)
    admin_page = await (
        await client.get("/turbine-tech-assist/admin", headers=owner)
    ).text()
    owner_profile = await (
        await client.get("/turbine-tech-assist/profile", headers=owner)
    ).text()
    user = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client)
        )
    ).text()

    assert "<summary>Content Changes (1)</summary>" in admin_page
    assert "· Kim · <a href='/turbine-tech-assist/undo/code:1:0'>" in admin_page
    assert "value='admin'" in admin_page
    assert "Content Changes" not in owner_profile
    assert "<summary>Content Changes (1)</summary>" in user and "Undo" not in user
    assert "<summary>Updates (1)</summary>" in user and ">Clear All</button>" in user
    assert user.count("aria-label='Clear this one'>✕</button>") == 2
    assert user.count("aria-label='Clear all of these'>Clear</button>") == 2

    r = await post(client, "profile", {"do": "hide", "id": "3", "group": "other"})
    text = await r.text()

    assert r.url.query_string == "" and "cleared" not in text
    assert "id='n-other'><form" in text and "data-keep-place" in text
    assert [n["new"] for n in accounts.notes] == [0, 1]

    r = await post(client, "profile", {"do": "seen", "group": "all", "id": "3"})

    assert r.url.path.endswith("/profile") and "cleared" not in await r.text()
    assert [n["new"] for n in accounts.notes] == [0, 0]


async def test_an_unknown_setting_is_refused(client):
    r = await post(client, "profile", {"do": "everything"})

    assert r.status == 400


async def test_settings_send_an_admin_request_once(client, site, sent):
    first = await post(client, "profile", {"do": "admin"})
    again = await post(client, "profile", {"do": "admin"})

    assert "sent to the owner" in await first.text()
    assert "already waiting" in await again.text()
    assert site.requests["admin"] == {APPROVED: "Sam"}
    assert sent.emails.await_count == 1
    email = sent.emails.await_args
    assert email.args[0].startswith("Admin request from Sam\n")
    assert email.args[1] == "admin?open=requests"


async def test_admins_are_not_offered_admin_rights(client):
    headers = await signed_in(client, 9999)

    text = await (
        await client.get("/turbine-tech-assist/profile", headers=headers)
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
            "/turbine-tech-assist/profile", headers=await signed_in(client)
        )
    ).text()

    assert "<b>Name:</b> Sam Smith" in text
    assert "Only the owner can change it." in text
    assert "name='name'" not in text
