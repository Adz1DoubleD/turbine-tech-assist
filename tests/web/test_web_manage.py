from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, form_token, signed_in

import turbine_tech_assist
from turbine_tech_assist.actions import codes as code_actions
from turbine_tech_assist.actions import deletes
from turbine_tech_assist.actions import parts as part_actions

OWNER = 9999
ADMIN = 4444


@pytest.fixture
def db(monkeypatch, site):
    site["turbine_tech_assist_admins"][ADMIN] = "admin"
    m = SimpleNamespace(
        codes=[],
        part_adds=[],
        part_updates=[],
        deleted=[],
        notes=[],
        requests=[],
        sent=AsyncMock(),
    )

    async def code_add(**kwargs):
        m.codes.append(kwargs)
        return 77

    async def part_add(part_no, description, **kwargs):
        m.part_adds.append((part_no, description, kwargs))
        return 88

    async def part_update(part_id, values, edited_by=None, edited_at=None, old=None):
        m.part_updates.append((part_id, values, edited_by, old))
        return True

    async def delete_entry(table, column, value):
        m.deleted.append((table, column, value))
        return True

    async def notify(*args, **kwargs):
        m.notes.append((args, kwargs))

    async def request_add(kind, target, label, user_id, name):
        m.requests.append((kind, str(target), label, user_id, name))
        return 3

    for module in (code_actions, part_actions):
        monkeypatch.setattr(module, "send_notification_turbine_tech_assist", notify)
        monkeypatch.setattr(module, "delete_entry", delete_entry)
    monkeypatch.setattr(code_actions, "fault_code_add", code_add)
    monkeypatch.setattr(part_actions, "part_add", part_add)
    monkeypatch.setattr(part_actions, "part_update", part_update)
    monkeypatch.setattr(deletes, "delete_request_add", request_add)
    turbine_tech_assist.application.bot.send_message = m.sent
    return m


async def post(client, path, data, user_id=OWNER):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers)
    return await client.post(
        f"/turbine-tech-assist/{path}",
        data={"csrf": token, **data},
        headers=headers,
    )


@pytest.mark.parametrize(
    "path",
    ["codes/new", "codes/5/edit", "codes/5/remove", "parts/new", "parts/1/edit"],
)
async def test_people_who_are_not_admins_are_turned_away(client, db, path):
    headers = await signed_in(client, APPROVED)

    page = await client.get(f"/turbine-tech-assist/{path}", headers=headers)
    sent = await post(client, path, {"code": "X"}, APPROVED)

    assert page.status == sent.status == 403
    assert db.codes == db.part_adds == db.deleted == []


async def test_adding_a_code_saves_it_and_opens_it(client, site, db):
    r = await post(
        client, "codes/new", {"code": " E200 ", "advice": "Reset", "parts": "Fuse"}
    )

    text = await r.text()
    assert r.url.path == "/turbine-tech-assist/codes/77"
    assert "✅ Code E200 added." in text
    assert "Reset" in text
    assert site["codes"]["E200"]["added_by"] == "Sam"
    assert db.notes[0][0][1:] == ("code_added", "E200", "Reset", "Fuse")


async def test_adding_a_code_that_exists_keeps_what_was_typed(client, site, db):
    r = await post(client, "codes/new", {"code": "E100", "advice": "Mine"})

    text = await r.text()
    assert "already exists" in text
    assert ">Mine</textarea>" in text
    assert db.codes == []


async def test_editing_a_code_by_an_admin_keeps_history_and_offers_undo(
    client, site, db
):
    r = await post(
        client, "codes/5/edit", {"advice": "New way", "parts": "Seal kit"}, ADMIN
    )

    code = site["codes"]["E100"]
    assert "✅ Saved" in await r.text()
    assert code["advice"] == "New way"
    assert code["edits"][-1]["changes"] == {"advice": ["Reset <the> pump", "New way"]}
    assert db.notes[0][1]["undo"] == "turbine:undo:code:5:0"


async def test_the_owner_removes_a_code_straight_away(client, site, db):
    r = await post(client, "codes/5/remove", {})

    assert "✅ Code E100 has been removed." in await r.text()
    assert "E100" not in site["codes"]
    assert db.deleted == [("codes", "code", "E100")]


async def test_an_admin_asks_the_owner_to_remove_a_code(client, site, db):
    r = await post(client, "codes/5/remove", {}, ADMIN)

    assert "Sent to the owner" in await r.text()
    assert "E100" in site["codes"]
    assert db.requests == [("code", "E100", "E100", ADMIN, "Sam")]
    assert db.sent.await_args.args[0] == turbine_tech_assist.SETTINGS.alerts_chat_id


async def test_the_remove_page_says_who_decides(client, db):
    owner = await (
        await client.get(
            "/turbine-tech-assist/codes/5/remove",
            headers=await signed_in(client, OWNER),
        )
    ).text()
    admin = await (
        await client.get(
            "/turbine-tech-assist/codes/5/remove",
            headers=await signed_in(client, ADMIN),
        )
    ).text()

    assert "Yes, Remove" in owner
    assert "Yes, Ask the Owner" in admin
    assert "has to approve" in admin


async def test_adding_a_part_cleans_it_up_like_the_bot(client, site, db):
    r = await post(
        client,
        "parts/new",
        {"part_no": " pn9 ", "description": "Valve", "stock_no": "-", "location": "b1"},
    )

    assert r.url.path == "/turbine-tech-assist/parts"
    assert db.part_adds == [
        ("PN9", "Valve", {"added_by": "Sam", "stock_no": "", "location": "B1"})
    ]
    assert site["parts"][-1]["part_no"] == "PN9"


async def test_editing_several_part_fields_is_one_edit_and_one_alert(client, site, db):
    r = await post(
        client,
        "parts/1/edit",
        {
            "part_no": "PN123",
            "stock_no": "998877",
            "location": "c2",
            "description": "YAW MOTOR NEW",
        },
    )

    part = site["parts"][0]
    assert "✅ Saved" in await r.text()
    assert db.part_updates == [
        (
            1,
            {"location": "C2", "description": "YAW MOTOR NEW"},
            "Sam",
            {"location": "B016", "description": "YAW MOTOR"},
        )
    ]
    assert len(db.notes) == 1
    assert len(part["edits"]) == 1


async def test_a_part_number_already_used_is_refused_and_kept(client, site, db):
    site["parts"].append({"id": 2, "part_no": "PN777", "description": "Other"})

    r = await post(
        client,
        "parts/1/edit",
        {"part_no": "pn777", "description": "YAW MOTOR", "location": "B016"},
    )

    text = await r.text()
    assert "PN777 already exists" in text
    assert "value='pn777'" in text
    assert db.part_updates == []


async def test_removing_a_part(client, site, db):
    r = await post(client, "parts/1/remove", {})

    assert "Part PN123 removed" in await r.text()
    assert site["parts"] == []
