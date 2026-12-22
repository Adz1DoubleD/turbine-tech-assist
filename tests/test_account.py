from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from site_setup import APPROVED, STRANGER, form_token, signed_in
from turbine_tech_assist import people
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


async def test_notifications_are_one_switch_per_device_not_per_kind(client, accounts):
    for who in (9999, APPROVED):
        page = await (
            await client.get(
                "/turbine-tech-assist/profile", headers=await signed_in(client, who)
            )
        ).text()
        assert "Device Notifications" not in page and "Turn Off" not in page
        assert "id='push-row'" in page or "id='finger-row'" in page

    for kind in ("replies", "submitted", "decisions"):
        r = await post(client, "profile", {"do": kind})
        assert r.status == 400


async def test_notifications_are_grouped_and_cleared(client, accounts):
    accounts.notes += [
        {
            "id": 3,
            "kind": "decision",
            "text": "Declined: Fault code E1\n\nWhy: Already covered by E2",
            "path": "",
            "undo_ref": None,
            "sent_at": datetime(2026, 12, 11, 9, 30),
            "by_name": "Kim",
        },
        {
            "id": 1,
            "kind": "account",
            "text": "Your access request was declined.",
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

    assert "Content Changes" not in admin_page and "Undo" not in admin_page
    assert "Content Changes" not in owner_profile
    assert "<summary>Contributions (1)</summary>" in user
    assert "Declined: Fault code E1" in user and "Why: Already covered by E2" in user
    assert ">Clear All</button>" in user
    assert "<summary>Account (1)</summary>" in user
    assert "<div class='card notice info' id='n-account'>" in user
    assert user.count("aria-label='Clear this one'>✕</button>") == 2
    assert user.count("aria-label='Clear all of these'>Clear</button>") == 2

    r = await post(client, "profile", {"do": "hide", "id": "3", "group": "decision"})
    text = await r.text()

    assert r.url.query_string == "" and "cleared" not in text
    assert "id='n-account'><form" in text and "data-keep-place" in text
    assert "<summary>Contributions" not in text
    assert [n["new"] for n in accounts.notes] == [0, 1]

    r = await post(client, "profile", {"do": "seen", "group": "all", "id": "3"})

    assert r.url.path.endswith("/profile") and "cleared" not in await r.text()
    assert [n["new"] for n in accounts.notes] == [0, 0]


async def test_an_unknown_setting_is_refused(client):
    r = await post(client, "profile", {"do": "everything"})

    assert r.status == 400


async def test_there_is_no_asking_for_admin_rights(client, site, sent):
    r = await post(client, "profile", {"do": "admin"})

    assert r.status == 400
    assert set(site.requests) == {"access", "name"}
    sent.emails.assert_not_awaited()


async def test_profile_links_to_your_submissions_and_reporting_a_problem(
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
    site.waiting.append({"kind": "code", "id": 7, "code": "E9", "added_by": APPROVED})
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

    assert "Admin rights" not in owner and "Admin rights" not in user
    assert "Your submissions" not in owner and "Report a problem" not in owner
    assert (
        "<a href='/turbine-tech-assist/waiting'><span class='grow'>"
        "Waiting for Approval<span class='sub'>What you&#x27;ve sent, and what&#x27;s "
        "been decided</span></span><span class='muted'>1</span></a>"
    ) in user
    assert (
        "<a href='/turbine-tech-assist/feedback'><span class='grow'>Problems and Ideas"
    ) in user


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
        "<span class='sub'>Shown on your contributions</span></span>"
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


async def test_the_feedback_form_is_for_the_website_and_points_entries_to_edit(
    client, site
):
    form = await (
        await client.get(
            "/turbine-tech-assist/feedback?new", headers=await signed_in(client)
        )
    ).text()

    assert "<h1>Report a Problem or Idea</h1>" in form
    assert "Spotted a mistake in an entry? Edit it directly" in form
    assert "admin rights" not in form.lower()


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

    site.requests["access"] = {APPROVED: "Sam"}
    admin_page = await (
        await client.get("/turbine-tech-assist/admin", headers=owner)
    ).text()
    assert "<div class='card notice ' id='n-people'><details>" in admin_page
    assert "<summary>People (2)</summary>" in admin_page

    await post(client, "profile", {"do": "seen", "group": "all", "id": "5"}, 9999)

    assert [n["new"] for n in accounts.notes] == [1, 0]
