from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, form_token, signed_in

import turbine_tech_assist
from turbine_tech_assist.actions import deletes
from turbine_tech_assist.actions import users as user_actions
from turbine_tech_assist.web import people

OWNER = 9999
ADMIN = 4444
NEWBIE = 5555
PEOPLE = [
    {"user_id": OWNER, "username": "boss", "last_login": datetime(2026, 11, 1)},
    {"user_id": ADMIN, "username": "ann", "last_login": None},
    {"user_id": APPROVED, "username": "Sam Smith", "last_login": None},
    {"user_id": NEWBIE, "username": "new_bie", "last_login": None},
]


@pytest.fixture
def db(monkeypatch, site):
    site["turbine_tech_assist_admins"][ADMIN] = "@ann"
    m = SimpleNamespace(calls=[], told=[])

    async def users_get():
        return [dict(p) for p in PEOPLE]

    async def user_get(user_id):
        return next((dict(p) for p in PEOPLE if p["user_id"] == user_id), None)

    def record(name):
        async def call(*args, **kwargs):
            m.calls.append((name, *args))
            return True

        return call

    async def tell(user_id, text, *args, **kwargs):
        m.told.append((user_id, text))

    monkeypatch.setattr(people, "users_get", users_get)
    monkeypatch.setattr(people, "user_get", user_get)
    for name in (
        "admin_add",
        "admin_remove",
        "user_approve",
        "user_revoke",
        "request_remove",
    ):
        monkeypatch.setattr(user_actions, name, record(name))
    monkeypatch.setattr(
        user_actions, "send_notification_turbine_tech_assist", AsyncMock()
    )
    monkeypatch.setattr(user_actions, "tell_user", tell)
    monkeypatch.setattr(deletes, "tell_user", tell)
    monkeypatch.setattr(deletes, "delete_request_remove", AsyncMock())
    monkeypatch.setattr(deletes, "delete_entry", record("delete_entry"))
    monkeypatch.setattr(deletes, "send_notification_turbine_tech_assist", AsyncMock())
    turbine_tech_assist.application.bot.send_message = AsyncMock()
    return m


async def get(client, path, user_id=OWNER):
    headers = await signed_in(client, user_id)
    return await client.get(f"/turbine-tech-assist/{path}", headers=headers)


async def post(client, path, user_id=OWNER):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers)
    return await client.post(
        f"/turbine-tech-assist/{path}", data={"csrf": token}, headers=headers
    )


async def test_admins_see_everyone_with_their_role(client, db):
    text = await (await get(client, "users", ADMIN)).text()

    assert "👥 Users (4)" in text
    assert "👑 <a href='/turbine-tech-assist/users/9999'>@boss</a>" in text
    assert "🛡️ <a href='/turbine-tech-assist/users/4444'>@ann</a>" in text
    assert "✅ <a href='/turbine-tech-assist/users/1111'>Sam Smith</a>" in text
    assert "🔒 <a href='/turbine-tech-assist/users/5555'>@new_bie</a>" in text
    assert "01 Nov 2026" in text


async def test_the_user_list_can_be_searched(client, db):
    text = await (await get(client, "users?q=ann")).text()

    assert "@ann" in text
    assert "@boss" not in text


async def test_people_who_are_not_admins_cannot_see_users(client, db):
    r = await get(client, "users", APPROVED)

    assert r.status == 403


@pytest.mark.parametrize(
    "user_id,actions",
    [
        (NEWBIE, ["access_add"]),
        (APPROVED, ["admin_add", "access_remove"]),
        (ADMIN, ["admin_remove", "access_remove"]),
        (OWNER, []),
    ],
)
async def test_the_owner_sees_what_can_change(client, db, user_id, actions):
    text = await (await get(client, f"users/{user_id}")).text()

    for action in ["access_add", "admin_add", "admin_remove", "access_remove"]:
        assert (f"/users/{user_id}/{action}'" in text) is (action in actions)


async def test_admins_see_a_user_but_cannot_change_them(client, db):
    card = await (await get(client, f"users/{NEWBIE}", ADMIN)).text()
    change = await post(client, f"users/{NEWBIE}/access_add", ADMIN)

    assert "access_add" not in card
    assert change.status == 403
    assert db.calls == []


async def test_the_owner_asks_before_changing_and_then_changes(client, site, db):
    confirm = await (await get(client, f"users/{APPROVED}/admin_add")).text()
    r = await post(client, f"users/{APPROVED}/admin_add")

    assert "Make Sam Smith an admin?" in confirm
    assert "✅ Now an admin." in await r.text()
    assert ("admin_add", APPROVED, "Sam Smith") in db.calls
    assert site["turbine_tech_assist_admins"][APPROVED] == "Sam Smith"


async def test_a_change_that_does_not_fit_the_role_does_nothing(client, db):
    r = await post(client, f"users/{NEWBIE}/admin_remove")

    assert "Nothing to change" in await r.text()
    assert db.calls == []


async def test_the_owner_sees_and_decides_requests(client, site, db):
    site["pending_access_requests"] = {NEWBIE: "@new_bie"}
    site["pending_delete_requests"] = {
        3: {
            "id": 3,
            "kind": "code",
            "target": "E100",
            "label": "E100",
            "user_id": ADMIN,
            "name": "@ann",
        }
    }

    home = await (await get(client, "")).text()
    page = await (await get(client, "requests")).text()
    access = await post(client, f"requests/access/{NEWBIE}/approve")
    delete = await post(client, "requests/delete/3/deny")

    assert "📥 Requests (2)" in home
    assert "<b>@new_bie</b> wants access" in page
    assert "wants to delete the code: E100" in page
    assert "✅ Gave @new_bie access." in await access.text()
    assert NEWBIE in site["turbine_tech_assist_approved"]
    assert "❌ Kept the code: E100" in await delete.text()
    assert "E100" in site["codes"]
    assert (ADMIN, "❌ The owner kept the code you asked to delete: E100") in db.told


async def test_only_the_owner_sees_requests(client, site, db):
    home = await (await get(client, "", ADMIN)).text()
    page = await get(client, "requests", ADMIN)
    decide = await post(client, f"requests/access/{NEWBIE}/approve", ADMIN)

    assert "/turbine-tech-assist/requests" not in home
    assert page.status == decide.status == 403


@pytest.fixture
def sends(monkeypatch):
    sent = AsyncMock(return_value=(3, 1, ["@ann", "@boss", "Sam Smith"]))
    monkeypatch.setattr(people, "send_notification_turbine_tech_assist", sent)
    return sent


async def send(client, data, user_id=OWNER):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers)
    return await client.post(
        "/turbine-tech-assist/broadcast", data={"csrf": token, **data}, headers=headers
    )


async def test_a_broadcast_is_previewed_before_it_goes(client, db, sends):
    r = await send(client, {"audience": "admins", "message": "Site closed <Friday>"})

    text = await r.text()
    assert "Send to Admins only?" in text
    assert "Site closed &lt;Friday&gt;" in text
    sends.assert_not_awaited()


@pytest.mark.parametrize("audience,sent_to", [("all", "all"), (str(NEWBIE), NEWBIE)])
async def test_a_confirmed_broadcast_is_sent(client, db, sends, audience, sent_to):
    r = await send(client, {"audience": audience, "message": "Hello", "confirm": "1"})

    text = await r.text()
    sends.assert_awaited_once_with(
        action="broadcast", message="Hello", audience=sent_to
    )
    assert "Sent: <b>3</b>" in text
    assert "Blocked the bot: <b>1</b>" in text


async def test_only_the_owner_broadcasts(client, db, sends):
    home = await (await get(client, "", ADMIN)).text()
    r = await send(client, {"audience": "all", "message": "Hi", "confirm": "1"}, ADMIN)

    assert "/turbine-tech-assist/broadcast" not in home
    assert r.status == 403
    sends.assert_not_awaited()


async def test_the_broadcast_form_lists_who_it_can_go_to(client, db):
    text = await (await get(client, "broadcast")).text()

    assert "<option value='all' selected>Everyone</option>" in text
    assert "<option value='admins'>Admins only</option>" in text
    assert f"<option value='{NEWBIE}'>@new_bie</option>" in text


async def test_the_owner_flips_notify_users_switches(client, db, monkeypatch):
    flipped = []

    async def flip(verb):
        flipped.append(verb)

    monkeypatch.setattr(people, "flip_notify", flip)

    page = await (await get(client, "notify-users")).text()
    r = await post(client, "notify-users", OWNER)
    admin = await get(client, "notify-users", ADMIN)

    assert "✅ ➕ Added" in page and "❌ ✏️ Edited" in page
    assert "✅ Saved" in await r.text()
    assert flipped == [""]
    assert admin.status == 403
