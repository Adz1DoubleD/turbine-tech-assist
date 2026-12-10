from types import SimpleNamespace

import pytest
from web_setup import form_token, signed_in

from turbine_tech_assist.actions import vessels as vessel_actions
from turbine_tech_assist.actions.vessels import check_vessel
from turbine_tech_assist.store import DATA

OWNER = 9999
ADMIN = 4444
HOME = "/turbine-tech-assist/"


@pytest.fixture
def db(monkeypatch, site):
    site.admins[ADMIN] = "admin"
    site.vessels = [{"id": 1, "name": "Boat One", "draft": 1.8, "added_by": "Ann"}]
    m = SimpleNamespace(added=[], updated=[], removed=[])

    async def vessel_add(name, draft, sail_time, added_by):
        m.added.append((name, draft, sail_time, added_by))
        return 7

    async def vessel_update(vessel_id, name, draft, sail_time):
        m.updated.append((vessel_id, name, draft, sail_time))

    async def vessel_remove(vessel_id):
        m.removed.append(vessel_id)
        return True

    monkeypatch.setattr(vessel_actions, "vessel_add", vessel_add)
    monkeypatch.setattr(vessel_actions, "vessel_update", vessel_update)
    monkeypatch.setattr(vessel_actions, "vessel_remove", vessel_remove)
    m.settings = {}

    async def setting_save(name, value):
        m.settings[name] = value

    monkeypatch.setattr(vessel_actions, "setting_save", setting_save)
    return m


async def post(client, path, data, user_id=ADMIN):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers)
    return await client.post(
        f"{HOME}{path}", data={"csrf": token, **data}, headers=headers
    )


@pytest.mark.parametrize(
    ("name", "draft", "sail", "expected"),
    [
        ("  Boat   Two ", "2,1m", "", ("Boat Two", 2.1, None)),
        ("Boat Two", "2.1", "6am", ("Boat Two", 2.1, "06:00")),
        ("Boat Two", "2.1", "7pm", ("Boat Two", 2.1, "19:00")),
        ("Boat Two", "2.1", "12am", ("Boat Two", 2.1, "00:00")),
        ("Boat Two", "2.1", "10:30", ("Boat Two", 2.1, "10:30")),
        ("Boat Two", "2.1", "1930", ("Boat Two", 2.1, "19:30")),
        ("", "1.8", "", "The name must be"),
        ("Boat Two", "deep", "", "must be a number"),
        ("Boat Two", "0", "", "must be 0.1 to 10 m"),
        ("Boat Two", "2.1", "25:00", "must be a time of day"),
        ("Boat Two", "2.1", "13pm", "must be a time of day"),
        ("Boat Two", "2.1", "noon", "must be a time of day"),
        ("boat one", "1.5", "", "already a vessel called boat one"),
    ],
)
def test_a_vessel_is_checked(monkeypatch, name, draft, sail, expected):
    monkeypatch.setattr(DATA, "vessels", [{"id": 1, "name": "Boat One", "draft": 1.8}])

    tidy, metres, sail_time, why = check_vessel(name, draft, sail)

    if isinstance(expected, str):
        assert expected in why and metres is None
    else:
        assert (tidy, metres, sail_time, why) == (*expected, "")


async def test_admins_see_the_vessels_and_others_do_not(client, db):
    admin = await client.get(f"{HOME}vessels", headers=await signed_in(client, ADMIN))
    user = await client.get(f"{HOME}vessels", headers=await signed_in(client))
    panel = await (
        await client.get(f"{HOME}admin", headers=await signed_in(client, ADMIN))
    ).text()

    text = await admin.text()
    assert admin.status == 200 and user.status == 403
    assert (
        f"href='{HOME}vessels/1'><span><b>Boat One</b><br>"
        "<span class='muted'>Draft: 1.8 m</span></span></a>"
    ) in text
    assert f"href='{HOME}vessels'>Vessels (1)</a>" in panel


async def test_an_admin_adds_a_vessel(client, site, db):
    r = await post(
        client, "vessels", {"name": "Boat Two", "draft": "2.1", "sail_time": "7pm"}
    )

    text = await r.text()
    assert "Added Boat Two: 2.1 m draft." in text
    assert "<b>Boat Two</b><br><span class='muted'>Draft: 2.1 m" in text
    assert "<br>Sail time: 19:00–05:00</span>" in text
    assert db.added == [("Boat Two", 2.1, "19:00", "Sam")]
    assert [v["name"] for v in site.vessels] == ["Boat One", "Boat Two"]


async def test_a_bad_vessel_is_refused_and_what_was_typed_is_kept(client, site, db):
    r = await post(client, "vessels", {"name": "Boat Two", "draft": "deep"})

    text = await r.text()
    assert "must be a number" in text and "value='Boat Two'" in text
    assert db.added == []


async def test_an_admin_changes_a_vessels_draft(client, site, db):
    r = await post(
        client, "vessels/1", {"name": "Boat One", "draft": "2", "sail_time": "06:00"}
    )

    assert "Saved Boat One." in await r.text()
    assert db.updated == [(1, "Boat One", 2.0, "06:00")]
    assert site.vessels[0]["draft"] == 2.0


async def test_an_admin_asks_the_owner_to_remove_a_vessel(
    client, site, db, monkeypatch
):
    from unittest.mock import AsyncMock

    from turbine_tech_assist.actions import deletes

    monkeypatch.setattr(deletes, "delete_request_add", AsyncMock(return_value=12))
    monkeypatch.setattr(deletes, "email_alert", AsyncMock())
    ask = await client.get(
        f"{HOME}vessels/1/remove", headers=await signed_in(client, ADMIN)
    )
    r = await post(client, "vessels/1/remove", {})

    assert "The owner has to approve it" in await ask.text()
    assert "Sent to the owner to approve" in await r.text()
    assert db.removed == [] and site.vessels[0]["name"] == "Boat One"
    assert site.delete_requests[12]["kind"] == "vessel"
    assert "delete the vessel: Boat One" in deletes.email_alert.await_args.args[0]


async def test_the_owner_removes_a_vessel_straight_away(client, site, db):
    r = await post(client, "vessels/1/remove", {}, OWNER)

    assert "Removed Boat One." in await r.text()
    assert db.removed == [1] and site.vessels == []


async def test_approving_a_vessel_delete_request_removes_it(site, db, monkeypatch):
    from unittest.mock import AsyncMock

    from turbine_tech_assist.actions import deletes

    monkeypatch.setattr(deletes, "delete_request_remove", AsyncMock())
    monkeypatch.setattr(deletes, "vessel_remove", AsyncMock(return_value=True))
    monkeypatch.setattr(deletes, "tell_user", AsyncMock())
    site.delete_requests = {
        12: {
            "id": 12,
            "kind": "vessel",
            "target": "1",
            "label": "Boat One",
            "user_id": ADMIN,
            "name": "Ann",
        }
    }

    status = await deletes.decide_delete(12, approve=True)

    assert status == "✅ Deleted the vessel: Boat One"
    deletes.vessel_remove.assert_awaited_once_with(1)
    assert site.vessels == []


async def test_an_unknown_vessel_is_not_found(client, db):
    r = await client.get(f"{HOME}vessels/99", headers=await signed_in(client, ADMIN))

    assert r.status == 404


@pytest.mark.parametrize(
    ("typed", "message", "saved"),
    [
        ("1,5 m", "Vessels now need 1.5 m under the keel.", {"keel_clearance": "1.5"}),
        ("1", "Nothing changed.", {}),
        ("lots", "must be a number of metres", {}),
        ("9", "must be 0 to 5 m", {}),
    ],
)
async def test_an_admin_changes_the_water_under_the_keel(
    client, site, db, typed, message, saved
):
    r = await post(client, "vessels/clearance", {"clearance": typed})

    text = await r.text()
    assert message in text
    assert db.settings == saved
    assert f"name='clearance' value='{site.keel_clearance:g}'" in text
