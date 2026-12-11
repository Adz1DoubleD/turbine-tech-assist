from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, form_token, signed_in

from turbine_tech_assist.actions import deletes
from turbine_tech_assist.actions import users as user_actions
from turbine_tech_assist.web import people
from turbine_tech_assist.web.browse import history

OWNER = 9999
ADMIN = 4444
NEWBIE = 5555
PEOPLE = [
    {"user_id": OWNER, "name": "boss", "last_login": datetime(2026, 11, 1)},
    {"user_id": ADMIN, "name": "ann", "last_login": None},
    {"user_id": APPROVED, "name": "Sam Smith", "last_login": None},
    {"user_id": NEWBIE, "name": "new_bie", "last_login": None},
]


@pytest.fixture
def db(monkeypatch, site):
    site.admins[ADMIN] = "@ann"
    site.names.update({p["user_id"]: p["name"] for p in PEOPLE})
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

    async def account_emails():
        return {OWNER: "boss@example.com", ADMIN: "ann@example.com"}

    monkeypatch.setattr(people, "account_emails", account_emails)
    monkeypatch.setattr(people, "user_get", user_get)
    for name in (
        "admin_add",
        "admin_remove",
        "user_approve",
        "user_revoke",
        "request_remove",
    ):
        monkeypatch.setattr(user_actions, name, record(name))
    monkeypatch.setattr(user_actions, "notes_add", AsyncMock())
    monkeypatch.setattr(user_actions, "tell_user", tell)
    monkeypatch.setattr(deletes, "tell_user", tell)
    monkeypatch.setattr(deletes, "delete_request_remove", AsyncMock())
    monkeypatch.setattr(deletes, "delete_entry", record("delete_entry"))
    monkeypatch.setattr(deletes, "send_notification_turbine_tech_assist", AsyncMock())
    return m


async def get(client, path, user_id=OWNER):
    headers = await signed_in(client, user_id)
    return await client.get(f"/turbine-tech-assist/{path}", headers=headers)


async def post(client, path, user_id=OWNER, data=None):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers)
    return await client.post(
        f"/turbine-tech-assist/{path}",
        data={"csrf": token, **(data or {})},
        headers=headers,
    )


async def test_admins_see_everyone_with_their_role(client, db):
    text = await (await get(client, "users", ADMIN)).text()

    assert "Users (4)" in text
    for user_id, name, role in (
        (9999, "boss", "Owner"),
        (4444, "ann", "Admin"),
        (1111, "Sam Smith", "User"),
        (5555, "new_bie", "No access"),
    ):
        assert (
            f"<a href='/turbine-tech-assist/users/{user_id}'>{name}</a><br>"
            f"<span class='muted'>{role}</span>"
        ) in text
    assert "Approved user" not in text
    assert "<td>01 Nov" in text


async def test_the_user_list_can_be_searched(client, db):
    text = await (await get(client, "users?q=ann")).text()

    assert "users/4444'>ann</a>" in text
    assert "users/9999'>boss</a>" not in text


async def test_the_user_list_can_be_searched_by_email(client, db):
    text = await (await get(client, "users?q=ANN@example")).text()

    assert "users/4444'>ann</a>" in text
    assert "users/9999'>boss</a>" not in text
    assert "Search by name or email" in text


async def test_a_user_shows_their_email_and_not_their_id(client, db):
    with_login = await (await get(client, f"users/{ADMIN}")).text()
    without = await (await get(client, f"users/{APPROVED}")).text()

    assert "Email: ann@example.com" in with_login
    assert f"ID: <code>{ADMIN}</code>" not in with_login and "ID:" not in without
    assert "No website login" in without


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
    assert ">Yes, make admin</button>" in confirm
    assert "</svg>Now an admin." in await r.text()
    assert ("admin_add", APPROVED, "Sam Smith") in db.calls
    assert site.admins[APPROVED] == "Sam Smith"


async def test_a_change_that_does_not_fit_the_role_does_nothing(client, db):
    r = await post(client, f"users/{NEWBIE}/admin_remove")

    assert "Nothing to change" in await r.text()
    assert db.calls == []


async def test_the_owner_sees_and_decides_requests(client, site, db):
    site.requests["access"] = {NEWBIE: "@new_bie"}
    site.delete_requests = {
        3: {
            "id": 3,
            "kind": "code",
            "target": "E100",
            "label": "E100",
            "user_id": ADMIN,
        }
    }

    home = page = await (await get(client, "admin")).text()
    access = await post(client, f"requests/access/{NEWBIE}/approve")
    delete = await post(client, "requests/delete/3/deny")

    assert "<summary>Requests (1)</summary>" in home
    assert "<summary>Delete Requests (1)</summary>" in home
    assert "<b>@new_bie</b> wants their access back" in page
    assert "wants to delete the code: E100" in page
    assert "</svg>Gave new_bie access." in await access.text()
    assert access.url.path.endswith("/admin") and access.url.query_string == ""
    again = await (await get(client, "admin")).text()
    assert "Gave new_bie access." not in again
    assert NEWBIE in site.approved
    twice = await post(client, f"requests/access/{NEWBIE}/deny")
    assert "That request has already been dealt with." in await twice.text()
    assert NEWBIE in site.approved
    assert "</svg>Kept the code: E100" in await delete.text()
    assert "E100" in site.codes
    assert (ADMIN, "The owner kept the code you asked to delete: E100") in db.told


async def test_only_the_owner_sees_requests(client, site, db):
    home = await (await get(client, "", ADMIN)).text()
    decide = await post(client, f"requests/access/{NEWBIE}/approve", ADMIN)

    assert "/turbine-tech-assist/requests" not in home
    assert decide.status == 403


async def test_only_the_owner_renames_someone(client, site, db, monkeypatch):
    renamed = []

    async def user_rename(user_id, name):
        renamed.append((user_id, name))

    monkeypatch.setattr(people, "user_rename", user_rename)
    edit = {"by": ADMIN, "at": "2026-12-01 09:00", "changes": {}}
    other = {"by": OWNER, "at": "2026-12-02 09:00", "changes": {}}
    monkeypatch.setitem(site.parts[0], "added_by", ADMIN)
    monkeypatch.setitem(site.parts[0], "edits", [edit, other])
    page = await (await get(client, f"users/{ADMIN}")).text()
    admin_page = await (await get(client, f"users/{APPROVED}", ADMIN)).text()
    r = await post(client, f"users/{ADMIN}/name", data={"name": "  Ann   Lee "})
    blank = await post(client, f"users/{ADMIN}/name", data={"name": " "})
    by_admin = await post(client, f"users/{APPROVED}/name", ADMIN, {"name": "X Y"})

    assert f"action='/turbine-tech-assist/users/{ADMIN}/name'" in page
    assert "/name'" not in admin_page
    assert "Name saved: Ann Lee" in await r.text()
    assert "The name can&#x27;t be blank." in await blank.text()
    assert by_admin.status == 403
    assert renamed == [(ADMIN, "Ann Lee")]
    assert site.admins[ADMIN] == "Ann Lee" and site.names[ADMIN] == "Ann Lee"
    assert site.parts[0]["added_by"] == ADMIN
    assert history(site.parts[0]) == (
        "<p class='muted history'>Added by Ann Lee<br>"
        "Edited by Ann Lee (2026-12-01 09:00), boss (2026-12-02 09:00)</p>"
    )


async def test_the_users_page_leaves_inviting_to_the_admin_page(client, db):
    owner = await (await get(client, "users")).text()

    assert "Invite Someone" not in owner


async def test_deletes_are_counted_and_can_be_sorted(client, db, monkeypatch):
    monkeypatch.setattr(people, "deletes_count", AsyncMock(return_value={ADMIN: 4}))

    text = await (await get(client, "users?sort=deletes")).text()
    one = await (await get(client, f"users/{ADMIN}")).text()

    assert "<th>Deletes</th>" in text and "Sort:" in text
    assert text.index(">ann</a>") < text.index(">boss</a>")
    assert "Deletes: 4" in one


async def test_users_are_listed_by_role_first_then_by_name_on_request(client, db):
    by_role = await (await get(client, "users")).text()
    by_name = await (await get(client, "users?sort=name")).text()

    def order(text):
        names = ("boss", "ann", "Sam Smith", "new_bie")
        return sorted(names, key=lambda n: text.index(f">{n}</a>"))

    assert order(by_role) == ["boss", "ann", "Sam Smith", "new_bie"]
    assert order(by_name) == ["ann", "boss", "new_bie", "Sam Smith"]
    assert "Sort: <b>Role</b>" in by_role


async def test_waiting_requests_show_on_admin_with_a_badge_for_the_owner(
    client, site, db
):
    site.requests["admin"] = {APPROVED: "Sam Smith"}
    site.delete_requests = {
        3: {
            "id": 3,
            "kind": "part",
            "target": "1",
            "label": "PN123 - YAW MOTOR",
            "user_id": ADMIN,
        }
    }

    admin_page = await (await get(client, "admin")).text()
    home = await (await get(client, "")).text()
    for_admin = await (await get(client, "", ADMIN)).text()

    assert "<h2>Notifications</h2>" in admin_page
    assert "<div class='card notice danger' id='n-deletes'>" in admin_page
    assert "<b>Sam Smith</b> wants admin rights" in admin_page
    assert "<b>ann</b> wants to delete the part: PN123 - YAW MOTOR" in admin_page
    assert f"/requests/admin/{APPROVED}/approve'" in admin_page
    assert "/requests/delete/3/deny'" in admin_page
    assert "<span class='badge' aria-label='2 waiting'>2</span>" in home
    assert "class='badge'" not in for_admin


async def test_no_requests_means_no_badge_and_no_requests_heading(client, db):
    admin_page = await (await get(client, "admin")).text()
    for_admin = await (await get(client, "admin", ADMIN)).text()

    assert "Notifications" not in admin_page and "class='badge'" not in admin_page
    assert "Invite Someone" in admin_page and "Invite Someone" not in for_admin
    assert "Import</a>" not in for_admin
