from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED, form_token, signed_in

from turbine_tech_assist.actions import codes as code_actions
from turbine_tech_assist.actions import deletes
from turbine_tech_assist.actions import parts as part_actions
from turbine_tech_assist.actions import task_lists as task_list_actions
from turbine_tech_assist.settings import SETTINGS

OWNER = 9999
ADMIN = 4444


@pytest.fixture
def db(monkeypatch, site):
    site["turbine_tech_assist_admins"][ADMIN] = "admin"
    m = SimpleNamespace(
        codes=[],
        part_adds=[],
        part_updates=[],
        task_list_adds=[],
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

    async def task_list_add(number, name):
        m.task_list_adds.append((number, name))
        return True

    monkeypatch.setattr(task_list_actions, "task_list_add", task_list_add)
    for module in (code_actions, part_actions, task_list_actions):
        monkeypatch.setattr(module, "send_notification_turbine_tech_assist", notify)
        monkeypatch.setattr(module, "delete_entry", delete_entry)
    monkeypatch.setattr(code_actions, "fault_code_add", code_add)
    monkeypatch.setattr(part_actions, "part_add", part_add)
    monkeypatch.setattr(part_actions, "part_update", part_update)
    monkeypatch.setattr(deletes, "delete_request_add", request_add)
    monkeypatch.setattr(deletes, "email_alert", m.sent)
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


async def test_adding_a_code_asks_first_then_saves_it_and_opens_it(client, site, db):
    typed = {"code": " E200 ", "advice": "Reset", "parts": "Fuse"}
    asked = await (await post(client, "codes/new", typed)).text()
    assert "<h1>Add fault code E200?</h1>" in asked
    assert "Yes, Add" in asked
    assert db.codes == []

    r = await post(client, "codes/new", {**typed, "confirm": "1"})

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
    assert "Delete request" in db.sent.await_args.args[0]
    assert db.sent.await_args.kwargs == {"path": "requests", "owner_only": True}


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
    typed = {
        "part_no": " pn9 ",
        "description": "Valve",
        "stock_no": "-",
        "location": "b1",
    }
    asked = await (await post(client, "parts/new", typed)).text()
    assert "<h1>Add PN9 – Valve?</h1>" in asked
    assert db.part_adds == []

    r = await post(client, "parts/new", {**typed, "confirm": "1"})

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


async def test_adding_a_task_asks_are_you_sure_first(client, db):
    asked = await post(
        client, "task-lists/new", {"number": "81", "name": " Lifting  Gear "}
    )

    text = await asked.text()
    assert "<h1>Add task list 81 Lifting Gear?</h1>" in text
    assert "Yes, Add" in text and "Similar" not in text
    assert db.task_list_adds == []

    r = await post(
        client,
        "task-lists/new",
        {"number": "81", "name": "Lifting Gear", "confirm": "1"},
    )

    assert r.url.path == "/turbine-tech-assist/task-lists"
    assert "✅ Task list added: 81 Lifting Gear" in await r.text()
    assert db.task_list_adds == [(81, "Lifting Gear")]
    assert SETTINGS.content.TASK_LISTS[81] == "Lifting Gear"
    assert db.notes[0][0][1:] == ("task_list_added", "81", "Lifting Gear")


async def test_a_used_task_number_is_never_overwritten(client, db):
    r = await post(client, "task-lists/new", {"number": "7", "name": "Lifting Gear"})

    text = await r.text()
    assert "7 is already used: Pump Seals" in text
    assert "value='Lifting Gear'" in text
    assert db.task_list_adds == []
    assert SETTINGS.content.TASK_LISTS[7] == "Pump Seals"


async def test_the_owner_deletes_a_task_after_being_asked(client, db):
    page = await client.get(
        "/turbine-tech-assist/task-lists/7/remove",
        headers=await signed_in(client, OWNER),
    )
    assert "<h1>Remove task list 7 Pump Seals?</h1>" in await page.text()

    r = await post(client, "task-lists/7/remove", {})

    assert "✅ Task list 7 removed." in await r.text()
    assert 7 not in SETTINGS.content.TASK_LISTS
    assert db.deleted == [("task_lists", "number", 7)]


async def test_an_admin_asks_the_owner_to_delete_a_task(client, db):
    r = await post(client, "task-lists/7/remove", {}, ADMIN)

    assert "Sent to the owner" in await r.text()
    assert 7 in SETTINGS.content.TASK_LISTS
    assert db.requests == [("task_list", "7", "7 Pump Seals", ADMIN, "Sam")]


@pytest.mark.parametrize("path", ["task-lists/new", "task-lists/7/remove"])
async def test_only_admins_change_tasks(client, db, path):
    headers = await signed_in(client, APPROVED)

    page = await client.get(f"/turbine-tech-assist/{path}", headers=headers)
    sent = await post(
        client, path, {"number": "81", "name": "X", "confirm": "1"}, APPROVED
    )
    listing = await (
        await client.get("/turbine-tech-assist/task-lists", headers=headers)
    ).text()

    assert page.status == sent.status == 403
    assert db.task_list_adds == db.deleted == []
    assert "Add Task List" not in listing and "🗑" not in listing


async def test_admins_see_add_and_delete_on_the_task_list(client, db):
    headers = await signed_in(client, ADMIN)

    text = await (
        await client.get("/turbine-tech-assist/task-lists", headers=headers)
    ).text()

    assert "href='/turbine-tech-assist/task-lists/new'>➕ Add Task List</a>" in text
    assert "href='/turbine-tech-assist/task-lists/7/remove'" in text
