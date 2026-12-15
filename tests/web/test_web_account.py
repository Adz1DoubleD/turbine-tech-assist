from datetime import datetime
from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, STRANGER, form_token, signed_in

from turbine_tech_assist.actions import users as user_actions
from turbine_tech_assist.web import people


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


async def test_the_owner_turns_content_changes_on_then_one_kind_off(client, accounts):
    owner = 9999
    page = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client, owner)
        )
    ).text()
    assert "Notify me about…" in page and "Feedback Replies" not in page
    assert page.count("Turn Off") == 0 and page.count("Turn On") == 2

    r = await post(client, "profile", {"do": "changes"}, owner)
    text = await r.text()

    defaults = {"replies"}
    assert "Content Changes: on" in text
    assert accounts.choices == {owner: defaults | {"added", "edited", "deleted"}}
    assert text.count("<li class=under>") == 3 and text.count("Turn Off") == 4

    r = await post(client, "profile", {"do": "edited"}, owner)
    assert "Content Changes (edited): off" in await r.text()
    assert accounts.choices == {owner: defaults | {"added", "deleted"}}

    r = await post(client, "profile", {"do": "changes"}, owner)
    assert "Content Changes: off" in await r.text()
    assert accounts.choices == {owner: defaults}


async def test_everyone_starts_with_replies_on_and_content_changes_off(
    client, accounts
):
    page = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client)
        )
    ).text()
    assert page.count("Turn Off") == 1 and page.count("Turn On") == 2
    assert "<li class=under>" not in page and ">Account</span>" not in page

    r = await post(client, "profile", {"do": "replies"})

    assert "Feedback Replies: off" in await r.text()
    assert accounts.choices == {APPROVED: set()}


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
            "id": 1,
            "kind": "account",
            "text": "Your admin request was declined.",
            "path": "",
            "undo_ref": None,
            "sent_at": datetime(2026, 12, 10, 9, 0),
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
    assert (
        "· Kim · <a href='/turbine-tech-assist/undo/code:1:0' "
        "data-ask='Undo this change?'"
    ) in admin_page
    assert "data-yes='Undo'>Undo</a>" in admin_page
    assert "value='admin'" in admin_page
    assert "<summary>Content Changes" not in owner_profile
    assert "<summary>Content Changes (1)</summary>" in user and "Undo" not in user
    assert "Updates" not in user and ">Clear All</button>" in user
    assert "<summary>Account (1)</summary>" in user
    assert "<div class='card notice info' id='n-account'>" in user
    assert user.count("aria-label='Clear this one'>✕</button>") == 2
    assert user.count("aria-label='Clear all of these'>Clear</button>") == 2

    r = await post(client, "profile", {"do": "hide", "id": "3", "group": "changes"})
    text = await r.text()

    assert r.url.query_string == "" and "cleared" not in text
    assert "id='n-account'><form" in text and "data-keep-place" in text
    assert "<summary>Content Changes" not in text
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

    assert "sent for approval" in await first.text()
    assert "already waiting" in await again.text()
    assert site.requests["admin"] == {APPROVED: "Sam"}
    assert sent.emails.await_count == 1
    email = sent.emails.await_args
    assert email.args[0].startswith("Admin request from Sam\n")
    assert email.args[1] == "admin?open=people"


async def test_admin_rights_are_a_row_for_people_who_arent_admins(
    client, site, accounts
):
    for user_id in (9999, APPROVED):
        accounts.store[user_id] = {
            "user_id": user_id,
            "email": f"{user_id}@example.com",
            "name": "Sam Smith",
            "password_hash": "x",
            "verified": 1,
            "failed_logins": 0,
        }
    owner = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client, 9999)
        )
    ).text()
    user = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client)
        )
    ).text()
    site.requests["admin"][APPROVED] = "Sam"
    waiting = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client)
        )
    ).text()

    assert "Admin rights" not in owner
    assert (
        "<a href='/turbine-tech-assist/profile' data-ask='Ask for admin "
        "rights?' data-detail='Admins can add and edit fault codes, spare parts and "
        "library pages, including photos and PDFs. Changes go live straight away; "
        "deletes need approving first.' data-yes='Ask for Admin Rights' "
        "data-post-do='admin'><span class='grow'>"
        "Admin rights<span class='sub'>"
    ) in user
    assert "<span class='muted'>Request</span></a>" in user
    assert "<span class='muted'>Waiting for approval</span></span>" in waiting
    assert "data-post-do='admin'" not in waiting


async def test_someone_not_approved_can_ask_for_access(client, site, sent):
    r = await post(client, "request-access", {}, STRANGER)

    assert "sent for approval" in await r.text()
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

    assert (
        "<a href='/turbine-tech-assist/profile/name' data-ask='Change your name' "
        "data-detail='Once the change is approved, it shows everywhere at once.' "
        "data-field='Full name' data-max='100' "
        "data-placeholder='First and last name' data-value='Sam Smith' "
        "data-yes='Ask to Change'><span class='grow'>Sam Smith"
        "<span class='sub'>Shown on your feedback and invites</span></span>"
        "<span class='muted'>Change</span></a>"
    ) in text
    assert (
        "href='/turbine-tech-assist/forgot' data-ask='Change your password?' "
        "data-detail='We&#x27;ll email a link to sam@example.com to choose a new "
        "password. It works for 1 hour.' data-yes='Send Link' data-action='profile' "
        "data-post-do='password'><span class='grow'>Password"
    ) in text
    assert "name='name'" not in text


async def test_a_password_link_is_emailed_from_profile(client, accounts):
    accounts.store[APPROVED] = {
        "user_id": APPROVED,
        "email": "sam@example.com",
        "name": "Sam Smith",
        "password_hash": "x",
        "verified": 1,
        "failed_logins": 0,
    }

    r = await post(client, "profile", {"do": "password"})

    assert "Link sent to sam@example.com. It works for 1 hour." in await r.text()
    assert [m[0] for m in accounts.mail] == ["sam@example.com"]
    assert "Choose a new password" in accounts.mail[0][1]


async def test_the_feedback_form_offers_admin_rights_to_people_who_arent_admins(
    client, site
):
    async def form_for(user_id):
        return await (
            await client.get(
                "/turbine-tech-assist/feedback?new",
                headers=await signed_in(client, user_id),
            )
        ).text()

    user = await form_for(APPROVED)
    owner = await form_for(9999)
    site.requests["admin"][APPROVED] = "Sam"
    waiting = await form_for(APPROVED)

    assert (
        "Rather add things yourself? "
        "<a href='/turbine-tech-assist/profile' data-ask='Ask for admin rights?'"
    ) in user
    assert "admin rights" not in owner and "admin request" not in owner
    assert "Your admin request is waiting for approval." in waiting
    assert "data-post-do='admin'" not in waiting


async def test_the_owners_people_card_and_clear_all(
    client, site, accounts, monkeypatch
):
    monkeypatch.setattr(people, "account_emails", AsyncMock(return_value={}))
    when = datetime(2026, 12, 14, 9, 0)
    accounts.notes += [
        {
            "id": 5,
            "kind": "joined",
            "text": "Jo Bloggs joined",
            "path": "users/7",
            "undo_ref": None,
            "sent_at": when,
            "by_name": None,
            "for": 9999,
            "new": 1,
        },
        {
            "id": 4,
            "kind": "account",
            "text": "Your name is now Adam.",
            "path": "",
            "undo_ref": None,
            "sent_at": when,
            "by_name": None,
            "for": 9999,
            "new": 1,
        },
    ]
    owner = await signed_in(client, 9999)

    admin_page = await (
        await client.get("/turbine-tech-assist/admin", headers=owner)
    ).text()
    assert "<div class='card notice info' id='n-people'><form" in admin_page
    assert "<summary>People (1)</summary>" in admin_page
    assert "users/7'>Jo Bloggs joined</a>" in admin_page

    site.requests["admin"] = {APPROVED: "Sam"}
    admin_page = await (
        await client.get("/turbine-tech-assist/admin", headers=owner)
    ).text()
    assert "<div class='card notice ' id='n-people'><details>" in admin_page
    assert "<summary>People (2)</summary>" in admin_page

    await post(client, "profile", {"do": "seen", "group": "all", "id": "5"}, 9999)

    assert [n["new"] for n in accounts.notes] == [1, 0]
