from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from site_setup import APPROVED, form_token, signed_in
from turbine_tech_assist import people
from turbine_tech_assist.actions import users as user_actions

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


async def test_the_owner_sees_everyone_with_their_role(client, db):
    text = await (await get(client, "users")).text()

    assert "People (4)" in text
    for user_id, name, role in (
        (9999, "boss", "Owner"),
        (4444, "ann", "Admin"),
        (5555, "new_bie", "No access"),
    ):
        assert (
            f"<a href='/turbine-tech-assist/users/{user_id}'><span class='grow'>{name}"
            f"<span class='sub'>{role}"
        ) in text
    assert (
        "<a href='/turbine-tech-assist/users/1111'><span class='grow'>Sam Smith<span class='sub'>"
        in text
    )
    assert "Last seen 01 Nov" in text


async def test_admins_see_people_with_access_and_their_emails(client, db):
    text = await (await get(client, "users", ADMIN)).text()

    assert "People (3)" in text and "new_bie" not in text
    assert "ann@example.com</span>" in text
    assert " · Last seen " in text and "Removed " not in text


async def test_the_user_list_can_be_searched(client, db):
    text = await (await get(client, "users?q=ann")).text()

    assert "users/4444'><span class='grow'>ann<" in text
    assert "users/9999'><span class='grow'>boss<" not in text


async def test_the_user_list_can_be_searched_by_email(client, db):
    text = await (await get(client, "users?q=ANN@example")).text()

    assert "users/4444'><span class='grow'>ann<" in text
    assert "users/9999'><span class='grow'>boss<" not in text
    assert "Search by name or email" in text


async def test_a_user_shows_their_email_and_not_their_id(client, db):
    with_login = await (await get(client, f"users/{ADMIN}")).text()
    without = await (await get(client, f"users/{APPROVED}")).text()

    assert (
        "<span class='grow'>Email</span><span class='muted'>ann@example.com</span>"
        in with_login
    )
    assert f"ID: <code>{ADMIN}</code>" not in with_login and "ID:" not in without
    assert "No website login" in without


async def test_everyone_sees_people_without_emails_or_last_seen(client, db):
    r = await get(client, "users", APPROVED)
    one = await (await get(client, f"users/{ADMIN}", APPROVED)).text()

    text = await r.text()
    assert r.status == 200 and "People (3)" in text
    assert "example.com" not in text and "Last seen" not in text
    assert "placeholder='Search by name'" in text
    assert "<span class='sub'>Added " in text and " · Invites " in text
    assert "Joined " not in text and "href='/turbine-tech-assist/users/" not in text
    assert "example.com" not in one and "Last seen" not in one
    assert "access_add" not in one and "/name'" not in one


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


async def test_the_owner_makes_someone_an_admin(client, site, db):
    opened = await get(client, f"users/{APPROVED}/admin_add")
    r = await post(client, f"users/{APPROVED}/admin_add")

    assert opened.url.path == f"/turbine-tech-assist/users/{APPROVED}"
    assert "</svg>Now an admin." in await r.text()
    assert ("admin_add", APPROVED, "Sam Smith") in db.calls
    assert site.admins[APPROVED] == "Sam Smith"


async def test_role_changes_ask_in_a_popup_and_only_removes_are_red(client, site, db):
    card = await (await get(client, f"users/{APPROVED}")).text()

    assert (
        "data-confirm='Make Sam Smith an admin?' data-yes='Make Admin' "
        "data-detail='They&#x27;ll be able to add, edit and remove anything "
        "straight away, and approve what users send in.' "
        "data-safe "
    ) in card
    assert (
        "data-confirm='Remove Sam Smith&#x27;s access?' data-yes='Remove Access' "
        "data-detail='They&#x27;ll be locked out.' method"
    ) in card
    assert "<button type='submit' class='danger'>Remove Access</button>" in card
    assert "<button type='submit'>Make Admin</button>" in card
    assert "Log Out All Their Devices" not in card


async def test_the_owner_logs_someone_out_of_every_device(client, site, db):
    site.devices[APPROVED] = [
        {"id": "a", "name": "iPhone", "session": "n"},
        {"id": "b", "name": "Mac", "session": "m"},
    ]
    card = await (await get(client, f"users/{APPROVED}")).text()
    r = await post(client, f"users/{APPROVED}/logout")

    assert "data-confirm='Log out all of Sam Smith&#x27;s devices?'" in card
    assert "<button type='submit' class='quiet'>Log Out All Their Devices" in card
    assert "Sam Smith is logged out everywhere." in await r.text()
    assert APPROVED not in site.devices


async def test_only_the_owner_logs_people_out(client, site, db):
    site.devices[APPROVED] = [{"id": "a", "name": "iPhone", "session": "n"}]

    r = await post(client, f"users/{APPROVED}/logout", ADMIN)

    assert r.status == 403 and site.devices[APPROVED]


async def test_a_change_that_does_not_fit_the_role_does_nothing(client, db):
    r = await post(client, f"users/{NEWBIE}/admin_remove")

    assert "Nothing to change" in await r.text()
    assert db.calls == []


async def test_the_owner_sees_and_decides_requests(client, site, db):
    site.requests["access"] = {NEWBIE: "@new_bie"}

    home = page = await (await get(client, "admin")).text()
    access = await post(client, f"requests/access/{NEWBIE}/approve")
    delete = await post(client, "requests/delete/3/deny")

    assert "<summary>People (1)</summary>" in home
    assert "Content Changes" not in home
    assert "<b>@new_bie</b> wants their access back" in page
    assert delete.status == 404
    assert "</svg>Gave new_bie access." in await access.text()
    assert access.url.path.endswith("/admin") and access.url.query_string == ""
    again = await (await get(client, "admin")).text()
    assert "Gave new_bie access." not in again
    assert NEWBIE in site.approved
    twice = await post(client, f"requests/access/{NEWBIE}/deny")
    assert "That request has already been dealt with." in await twice.text()
    assert NEWBIE in site.approved


async def test_only_the_owner_sees_requests(client, site, db):
    home = await (await get(client, "", ADMIN)).text()
    decide = await post(client, f"requests/access/{NEWBIE}/approve", ADMIN)

    assert "/turbine-tech-assist/requests" not in home
    assert decide.status == 403


async def test_only_the_owner_renames_someone(client, site, db, monkeypatch):
    renamed = []

    async def user_rename(user_id, name):
        renamed.append((user_id, name))

    monkeypatch.setattr(user_actions, "user_rename", user_rename)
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
    part = await (await get(client, "parts?q=PN123", APPROVED)).text()
    assert (
        f"<p class='muted history'>Added by <a href='/turbine-tech-assist/users/"
        f"{ADMIN}'>Ann Lee</a><br>Edited by <a href='/turbine-tech-assist/users/"
        f"{ADMIN}'>Ann Lee</a> (2026-12-01 09:00), <a href='/turbine-tech-assist/"
        f"users/{OWNER}'>boss</a> (2026-12-02 09:00)</p>"
    ) in part


async def test_inviting_is_on_the_people_page_not_profile(client, db):
    for who in (OWNER, ADMIN, APPROVED):
        people = await (await get(client, "users", who)).text()
        profile = await (await get(client, "profile", who)).text()

        assert (
            "<div class='heading'><h1>People" in people
            and "href='/turbine-tech-assist/invite'>Invite Someone</a></div>" in people
        )
        assert "Invite Someone" not in profile


async def test_contributions_add_up_and_can_be_sorted(client, db, monkeypatch):
    monkeypatch.setattr(
        user_actions,
        "contributions",
        lambda: {
            ADMIN: [{"added": 1, "edits": [{}, {}]}],
            OWNER: [{"added": 1, "edits": []}, {"added": 0, "edits": []}],
        },
    )

    text = await (await get(client, "users")).text()
    one = await (await get(client, f"users/{ADMIN}")).text()

    assert "Added 1 · Edited 2 · Invites 0" in text
    assert "Sort: <b>Contributions</b>" in text
    assert text.index("<span class='grow'>ann<") < text.index(
        "<span class='grow'>boss<"
    )
    assert (
        f"href='/turbine-tech-assist/users/{ADMIN}/contributions'><span class='grow'>"
        "Edited</span><span class='muted'>2</span>"
    ) in one
    assert "Approved" not in text and "Approved" not in one
    assert "Removed" not in text and "Removed" not in one


async def test_anyone_sees_contributions_and_the_owner_what_was_removed(
    client, db, monkeypatch
):
    from turbine_tech_assist import contributions

    monkeypatch.setattr(
        contributions,
        "users_contributions",
        lambda: {
            ADMIN: [
                {
                    "kind": "Fault code",
                    "item": {
                        "id": 5,
                        "code": "E100",
                        "added_at": datetime(2026, 12, 1),
                    },
                    "added": 1,
                    "edits": [{"by": ADMIN, "at": "2026-12-05 10:30"}],
                },
                {
                    "kind": "Library",
                    "item": {"id": 2, "title": "Oil change", "parent_id": 1},
                    "added": 0,
                    "edits": [{"by": ADMIN, "at": "2026-12-06 09:00"}],
                },
                {
                    "kind": "Spare part",
                    "item": {"id": 1, "part_no": "PN123", "description": "YAW MOTOR"},
                    "added": 0,
                    "edits": [{"by": ADMIN, "at": "2026-12-07 09:00"}],
                },
            ]
        },
    )
    theirs = await (await get(client, f"users/{ADMIN}/contributions")).text()
    seen = await (await get(client, f"users/{ADMIN}/contributions", APPROVED)).text()

    assert "<h1>ann&#x27;s Contributions</h1>" in theirs
    assert "<h2 id='fault-codes'>Fault Codes (1)</h2>" in theirs
    assert "href='/turbine-tech-assist/library/gearbox/oil-change'" in theirs
    assert "href='/turbine-tech-assist/parts?q=PN123'" in theirs
    assert "Vessels" not in theirs
    assert "<a class='chip' href='#fault-codes'>Fault Codes (1)</a>" in theirs
    assert "href='/turbine-tech-assist/codes/E100'><span>E100" in theirs
    assert "Added 01 Dec 2026 · Edited 1 time, last 05 Dec 2026" in theirs
    assert "Removed" not in theirs
    assert theirs.index("id='fault-codes'") < theirs.index("E100")
    assert f"href='/turbine-tech-assist/users/{ADMIN}'" in theirs
    assert "href='/turbine-tech-assist/codes/E100'><span>E100" in seen
    assert "Deleted" not in seen


async def test_your_contributions_shows_for_anyone_who_has_some(
    client, db, accounts, monkeypatch
):

    accounts.store[APPROVED] = {
        "user_id": APPROVED,
        "email": "sam@example.com",
        "name": "Sam Smith",
        "password_hash": "x",
        "verified": 1,
        "failed_logins": 0,
    }
    monkeypatch.setattr(user_actions, "contributions", lambda: {})
    before = await (await get(client, "profile", APPROVED)).text()
    monkeypatch.setattr(
        user_actions,
        "contributions",
        lambda: {APPROVED: [{"kind": "Fault code", "added": 1, "edits": [{}, {}]}]},
    )
    after = await (await get(client, "profile", APPROVED)).text()

    assert "Your Contributions" not in before and "<h2>History</h2>" not in before
    assert "<h2>Invite</h2>" not in before
    assert after.index(">Password<") < after.index(">Your Contributions<")
    assert (
        "<a href='/turbine-tech-assist/contributions'><span class='grow'>"
        "Your Contributions</span><span class='muted'>3</span></a>"
    ) in after


async def test_accepted_invites_are_counted_and_show_who_invited(
    client, db, monkeypatch
):
    invited = [
        dict(p, invited_by=ADMIN if p["user_id"] in (APPROVED, NEWBIE) else None)
        for p in PEOPLE
    ]
    monkeypatch.setattr(
        people, "users_get", AsyncMock(return_value=[dict(p) for p in invited])
    )
    monkeypatch.setattr(
        people,
        "user_get",
        AsyncMock(side_effect=lambda i: next(p for p in invited if p["user_id"] == i)),
    )

    text = await (await get(client, "users?sort=invites")).text()
    theirs = await (await get(client, f"users?invited_by={ADMIN}")).text()
    inviter = await (await get(client, f"users/{ADMIN}")).text()
    guest = await (await get(client, f"users/{NEWBIE}")).text()

    assert " · Invites " in text and "<b>Invites</b>" in text
    assert text.index("<span class='grow'>ann<") < text.index(
        "<span class='grow'>boss<"
    )
    assert "People (2)" in theirs and "Invited by ann" in theirs
    assert (
        "<span class='grow'>Sam Smith<" in theirs
        and "<span class='grow'>new_bie<" in theirs
    )
    assert "<span class='grow'>boss<" not in theirs
    assert (
        f"href='/turbine-tech-assist/users?invited_by={ADMIN}'><span class='grow'>Invites</span><span class='muted'>2</span>"
        in inviter
    )
    assert "Invited by" not in inviter
    assert (
        f"href='/turbine-tech-assist/users/{ADMIN}'><span class='grow'>Invited by</span><span class='muted'>ann</span>"
        in guest
    )
    assert (
        "<span class='gone'><span class='grow'>Invites</span><span class='muted'>0</span>"
        in guest
    )


async def test_people_can_be_listed_by_role_or_by_name(client, db):
    by_role = await (await get(client, "users?sort=role")).text()
    by_name = await (await get(client, "users?sort=name")).text()

    def order(text):
        names = ("boss", "ann", "Sam Smith", "new_bie")
        return sorted(names, key=lambda n: text.index(f"<span class='grow'>{n}<"))

    assert order(by_role) == ["boss", "ann", "Sam Smith", "new_bie"]
    assert order(by_name) == ["ann", "boss", "new_bie", "Sam Smith"]
    assert "<b>Role</b>" in by_role and "Sort: <a" in by_role


async def test_waiting_requests_show_on_admin_with_a_badge_for_the_owner(
    client, site, db
):
    site.requests["access"] = {NEWBIE: "new_bie"}

    admin_page = await (await get(client, "admin")).text()
    home = await (await get(client, "")).text()
    for_admin = await (await get(client, "", ADMIN)).text()

    assert "<h2>Notifications</h2>" in admin_page
    assert "<div class='card notice ' id='n-people'>" in admin_page
    assert "<b>new_bie</b> wants their access back" in admin_page
    assert f"/requests/access/{NEWBIE}/approve'" in admin_page
    assert "<span class='badge' aria-label='1 waiting'>1</span>" in home
    assert "class='badge'" not in for_admin


async def test_no_requests_means_no_badge_and_no_requests_heading(client, db):
    admin_page = await (await get(client, "admin")).text()
    for_admin = await (await get(client, "admin", ADMIN)).text()

    assert "Notifications" not in admin_page and "class='badge'" not in admin_page
    assert "Invite Someone" not in admin_page and "Invite Someone" not in for_admin
    assert "Import</a>" not in for_admin


async def test_profile_links_to_the_source_code_and_release_notes(client, db):
    from turbine_tech_assist import account

    text = await (await get(client, "profile", APPROVED)).text()

    assert "<h2>Developer</h2>" in text
    assert f"href='{account.LINKS['Homepage']}'" in text
    assert f"href='{account.LINKS['Changelog']}'" in text
    assert f"Built with Turbine Tech Assist {account.PROJECT['Version']}" in text
    assert text.index("<h2>My Devices</h2>") < text.index("<h2>Developer</h2>")


async def test_people_ask_to_change_their_name_and_the_owner_decides(
    client, site, db, accounts, monkeypatch
):
    saved, emailed, renamed = [], [], []
    accounts.store[APPROVED] = {
        "user_id": APPROVED,
        "email": "sam@example.com",
        "name": "Sam Smith",
        "password_hash": "x",
        "verified": 1,
        "failed_logins": 0,
    }

    async def name_request(user_id, new):
        saved.append((user_id, new))

    async def push_to(key, user_ids, text, url):
        emailed.append((text, url))

    async def user_rename(user_id, name):
        renamed.append((user_id, name))

    monkeypatch.setattr(user_actions, "name_request", name_request)
    monkeypatch.setattr(user_actions, "push_to", push_to)
    monkeypatch.setattr(user_actions, "email_alert", AsyncMock(return_value=True))
    monkeypatch.setattr(user_actions, "user_rename", user_rename)
    monkeypatch.setitem(site.requests, "name", {})

    short = await post(client, "profile/name", APPROVED, {"name": "Sam"})
    asked = await post(client, "profile/name", APPROVED, {"name": " Samuel  Smith "})
    profile = await (await get(client, "profile", APPROVED)).text()
    admin_page = await (await get(client, "admin")).text()
    approved = await post(client, f"requests/name/{APPROVED}/approve")
    again = await post(client, f"requests/name/{APPROVED}/approve")

    assert "Enter your full name: first and last." in await short.text()
    assert "Sent for approval." in await asked.text()
    assert saved[0] == (APPROVED, "Samuel Smith")
    assert "<span class='sub'>Waiting for approval: Samuel Smith</span>" in profile
    assert "Sam Smith</b> wants to be called <b>Samuel Smith</b>" in admin_page
    assert "has asked to be called Samuel Smith" in emailed[0][0]
    assert emailed[0][1] == "admin?open=people"
    assert "Renamed Sam Smith." in await approved.text()
    assert "already been dealt with" in await again.text()
    assert renamed == [(APPROVED, "Samuel Smith")]
    assert site.names[APPROVED] == "Samuel Smith"
    assert saved[-1] == (APPROVED, None)
    assert db.told[-1] == (APPROVED, "Your name is now Samuel Smith.")

    await post(client, "profile/name", APPROVED, {"name": "Sam Jones"})
    denied = await post(client, f"requests/name/{APPROVED}/deny")

    assert "Kept the name Samuel Smith." in await denied.text()
    assert renamed == [(APPROVED, "Samuel Smith")]
    assert db.told[-1] == (APPROVED, "Your name change to Sam Jones was declined.")


async def test_the_owner_changes_their_own_name_on_their_page(client, db, accounts):
    accounts.store[OWNER] = {
        "user_id": OWNER,
        "email": "boss@example.com",
        "name": "boss",
        "password_hash": "x",
        "verified": 1,
        "failed_logins": 0,
    }

    text = await (await get(client, "profile")).text()

    assert f"<li><a href='/turbine-tech-assist/users/{OWNER}'><span class='grow'>" in (
        text
    )
    assert "data-ask='Change your name'" not in text


async def test_the_invite_page_goes_back_to_profile_for_everyone(client, db):
    for who in (OWNER, ADMIN, APPROVED):
        text = await (await get(client, "invite", who)).text()

        assert "href='/turbine-tech-assist/profile'" in text
        assert "href='/turbine-tech-assist/admin'>" not in text.split("<h1>")[0]
