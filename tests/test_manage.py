from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from site_setup import APPROVED, form_token, signed_in
from turbine_tech_assist.actions import approvals
from turbine_tech_assist.actions import codes as code_actions
from turbine_tech_assist.actions import parts as part_actions
from turbine_tech_assist.actions import task_lists as task_list_actions
from turbine_tech_assist.store import DATA

OWNER = 9999
ADMIN = 4444


@pytest.fixture
def db(monkeypatch, site):
    site.admins[ADMIN] = "admin"
    m = SimpleNamespace(
        codes=[],
        part_adds=[],
        part_updates=[],
        task_list_adds=[],
        deleted=[],
        waiting_updates=[],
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

    async def task_list_add(number, name, added_by=None, status="live"):
        m.task_list_adds.append((number, name, added_by, status))
        return True

    async def waiting_update(kind, key, values):
        m.waiting_updates.append((kind, key, values))

    monkeypatch.setattr(task_list_actions, "task_list_add", task_list_add)
    for module in (code_actions, part_actions, task_list_actions):
        monkeypatch.setattr(module, "delete_entry", delete_entry)
        monkeypatch.setattr(module, "waiting_update", waiting_update)
    monkeypatch.setattr(code_actions, "fault_code_add", code_add)
    monkeypatch.setattr(part_actions, "part_add", part_add)
    monkeypatch.setattr(part_actions, "part_update", part_update)
    monkeypatch.setattr(approvals, "tell_admins", m.sent)
    return m


async def post(client, path, data, user_id=OWNER):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers)
    return await client.post(
        f"/turbine-tech-assist/{path}",
        data={"csrf": token, **data},
        headers=headers,
    )


async def test_a_users_new_code_waits_for_an_admin(client, site, db):
    r = await post(client, "codes/new", {"code": "E300", "advice": "Reset"}, APPROVED)

    text = await r.text()
    assert r.url.path == "/turbine-tech-assist/waiting"
    assert "Sent for approval" in text
    assert "E300" not in site.codes
    assert [w["code"] for w in site.waiting] == ["E300"]
    assert db.codes[0]["status"] == "waiting"
    assert db.sent.await_args.args[2] == "new:code:77"


async def test_a_users_edit_of_a_live_code_waits_and_blocks_another(client, site, db):
    r = await post(
        client, "codes/5/edit", {"advice": "Mine", "parts": "Seal kit"}, APPROVED
    )
    again = await (
        await client.get(
            "/turbine-tech-assist/codes/5/edit",
            headers=await signed_in(client, APPROVED),
        )
    ).text()

    code = site.codes["E100"]
    assert "Sent for approval" in await r.text()
    assert code["advice"] == "Reset <the> pump"
    assert code["pending"]["values"] == {"advice": "Mine", "parts": "Seal kit"}
    assert "A change to this is waiting for approval" in again
    assert "name='advice'" not in again


async def test_a_user_can_change_their_own_waiting_code_freely(client, site, db):
    site.waiting.append(
        {
            "kind": "code",
            "id": 77,
            "code": "E300",
            "advice": "",
            "parts": "",
            "added_by": APPROVED,
        }
    )

    r = await post(client, "codes/77/edit", {"advice": "Better", "parts": ""}, APPROVED)

    assert "still waiting for approval" in await r.text()
    assert db.waiting_updates == [("code", 77, {"advice": "Better", "parts": ""})]
    assert site.waiting[0]["advice"] == "Better"


async def test_someone_elses_waiting_code_is_not_found(client, site, db):
    site.waiting.append(
        {
            "kind": "code",
            "id": 77,
            "code": "E300",
            "advice": "",
            "parts": "",
            "added_by": OWNER,
        }
    )

    r = await client.get(
        "/turbine-tech-assist/codes/77/edit", headers=await signed_in(client, APPROVED)
    )

    assert r.status == 404


async def test_adding_a_code_saves_it_and_opens_it(client, site, db):
    typed = {"code": " E200 ", "advice": "Reset", "parts": "Fuse"}

    r = await post(client, "codes/new", typed)

    text = await r.text()
    assert r.url.path == "/turbine-tech-assist/codes/E200"
    assert "</svg>Code E200 added." in text
    assert "Reset" in text
    assert site.codes["E200"]["added_by"] == OWNER
    assert db.codes[0]["status"] == "live"


async def test_adding_a_code_that_exists_keeps_what_was_typed(client, site, db):
    r = await post(client, "codes/new", {"code": "E100", "advice": "Mine"})

    text = await r.text()
    assert "already exists" in text
    assert ">Mine</textarea>" in text
    assert db.codes == []


async def test_a_code_waiting_for_approval_cannot_be_added_again(client, site, db):
    site.waiting.append(
        {
            "kind": "code",
            "id": 77,
            "code": "E300",
            "advice": "",
            "parts": "",
            "added_by": APPROVED,
        }
    )

    r = await post(client, "codes/new", {"code": "e300", "advice": "Mine"})

    assert "e300 is already waiting for approval" in await r.text()
    assert db.codes == []


async def test_editing_a_code_by_an_admin_keeps_history(client, site, db):
    r = await post(
        client, "codes/5/edit", {"advice": "New way", "parts": "Seal kit"}, ADMIN
    )

    code = site.codes["E100"]
    assert "</svg>Saved" in await r.text()
    assert code["advice"] == "New way"
    assert code["edits"][-1]["changes"] == {"advice": ["Reset <the> pump", "New way"]}


async def test_an_admin_removes_a_code_straight_away(client, site, db):
    r = await post(client, "codes/5/remove", {}, ADMIN)

    assert "</svg>Code E100 has been removed." in await r.text()
    assert "E100" not in site.codes
    assert db.deleted == [("codes", "code", "E100")]


async def test_a_user_cant_remove_a_code(client, site, db):
    r = await post(client, "codes/5/remove", {}, APPROVED)

    assert "Only admins can remove things." in await r.text()
    assert "E100" in site.codes and db.deleted == []
    assert not site.codes["E100"].get("pending")


async def test_only_admins_get_a_remove_button(client, db):
    admin = await (
        await client.get(
            "/turbine-tech-assist/codes/E100", headers=await signed_in(client, ADMIN)
        )
    ).text()
    user = await (
        await client.get(
            "/turbine-tech-assist/codes/E100", headers=await signed_in(client, APPROVED)
        )
    ).text()
    old_page = await client.get(
        "/turbine-tech-assist/codes/5/remove", headers=await signed_in(client, OWNER)
    )

    assert "data-confirm='Remove fault code E100?' data-yes='Yes, Remove'" in admin
    assert "/remove" not in user and ">Remove<" not in user
    assert old_page.status == 404 and db.deleted == []


async def test_adding_a_part_cleans_it_up_like_the_bot(client, site, db):
    typed = {
        "part_no": " pn9 ",
        "description": "Valve",
        "stock_no": "-",
        "location": "b1",
    }
    r = await post(client, "parts/new", typed)

    assert r.url.path == "/turbine-tech-assist/parts"
    assert db.part_adds == [
        (
            "PN9",
            "Valve",
            {"added_by": OWNER, "stock_no": "", "location": "B1", "status": "live"},
        )
    ]
    assert site.parts[-1]["part_no"] == "PN9"


async def test_a_users_new_part_waits_for_an_admin(client, site, db):
    r = await post(
        client, "parts/new", {"part_no": "pn9", "description": "Valve"}, APPROVED
    )

    assert r.url.path == "/turbine-tech-assist/waiting"
    assert db.part_adds[0][2]["status"] == "waiting"
    assert [p["part_no"] for p in site.parts] == ["PN123"]
    assert [w["part_no"] for w in site.waiting] == ["PN9"]


async def test_editing_several_part_fields_is_one_edit(client, site, db):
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

    part = site.parts[0]
    assert "</svg>Saved" in await r.text()
    assert db.part_updates == [
        (
            1,
            {"location": "C2", "description": "YAW MOTOR NEW"},
            OWNER,
            {"location": "B016", "description": "YAW MOTOR"},
        )
    ]
    assert len(part["edits"]) == 1


async def test_a_part_number_already_used_is_refused_and_kept(client, site, db):
    site.parts.append({"id": 2, "part_no": "PN777", "description": "Other"})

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
    assert site.parts == []


async def test_adding_a_task_list(client, db):
    r = await post(
        client, "task-lists/new", {"number": "81", "name": " Lifting  Gear "}
    )

    assert r.url.path == "/turbine-tech-assist/task-lists"
    assert "</svg>Task list added: 81 Lifting Gear" in await r.text()
    assert db.task_list_adds == [(81, "Lifting Gear", OWNER, "live")]
    assert DATA.task_lists[81] == "Lifting Gear"


async def test_a_users_task_list_waits_for_an_admin(client, db):
    r = await post(client, "task-lists/new", {"number": "81", "name": "Gear"}, APPROVED)

    assert r.url.path == "/turbine-tech-assist/waiting"
    assert db.task_list_adds == [(81, "Gear", APPROVED, "waiting")]
    assert 81 not in DATA.task_lists


async def test_a_used_task_number_is_never_overwritten(client, db):
    r = await post(client, "task-lists/new", {"number": "7", "name": "Lifting Gear"})

    text = await r.text()
    assert "7 is already used: Pump Seals" in text
    assert "value='Lifting Gear'" in text
    assert db.task_list_adds == []
    assert DATA.task_lists[7] == "Pump Seals"


async def test_an_admin_deletes_a_task_list(client, db):
    DATA.task_list_info[7] = {"number": 7, "name": "Pump Seals", "edits": []}

    r = await post(client, "task-lists/7/remove", {}, ADMIN)

    assert "</svg>Task list 7 removed." in await r.text()
    assert 7 not in DATA.task_lists
    assert db.deleted == [("task_lists", "number", 7)]


async def test_a_user_cant_remove_a_task_list(client, db):
    DATA.task_list_info[7] = {"number": 7, "name": "Pump Seals", "edits": []}

    r = await post(client, "task-lists/7/remove", {}, APPROVED)

    assert "Only admins can remove things." in await r.text()
    assert 7 in DATA.task_lists and not DATA.task_list_info[7].get("pending")


async def test_task_lists_offer_add_only_when_a_search_finds_nothing(client, db):
    headers = await signed_in(client, APPROVED)

    text = await (
        await client.get("/turbine-tech-assist/task-lists", headers=headers)
    ).text()
    missing = await (
        await client.get("/turbine-tech-assist/task-lists?q=zzzz", headers=headers)
    ).text()

    add = "href='/turbine-tech-assist/task-lists/new'>Add Task List</a>"
    assert add not in text and add in missing
    assert "href='/turbine-tech-assist/task-lists/7/edit'>Edit</a>" in text


async def test_adding_a_code_asks_for_just_the_code_first(client):
    text = await (
        await client.get(
            "/turbine-tech-assist/codes/new", headers=await signed_in(client, OWNER)
        )
    ).text()

    assert "<form method='get' action='/turbine-tech-assist/codes/new'>" in text
    assert ">Next</button>" in text
    assert "name='advice'" not in text


@pytest.mark.parametrize("typed", ["E100", "e100", "  E100 "])
async def test_a_code_that_exists_is_found_before_anything_else_is_typed(client, typed):
    r = await client.get(
        "/turbine-tech-assist/codes/new",
        params={"code": typed},
        headers=await signed_in(client, OWNER),
    )

    text = await r.text()
    assert "Fault code <b>E100</b> already exists." in text
    assert "href='/turbine-tech-assist/codes/E100'>Open E100</a>" in text
    assert "href='/turbine-tech-assist/codes/5/edit'>Edit E100</a>" in text
    assert "name='advice'" not in text


async def test_a_new_code_goes_straight_to_its_advice_and_parts(client):
    text = await (
        await client.get(
            "/turbine-tech-assist/codes/new?code=E999",
            headers=await signed_in(client, OWNER),
        )
    ).text()
    user = await (
        await client.get(
            "/turbine-tech-assist/codes/new?code=E999",
            headers=await signed_in(client, APPROVED),
        )
    ).text()

    assert "Code: <b>E999</b>" in text
    assert "<input type='hidden' name='code' value='E999'>" in text
    assert "name='advice'" in text and "name='parts'" in text
    assert (
        "<form data-confirm='Add fault code {code}?' data-yes='Yes, Add' "
        "data-detail='It goes live for everyone straight away.' data-safe "
    ) in text
    assert "<button type='submit'>Add Fault Code</button>" in text
    assert (
        "data-yes='Send for Approval' "
        "data-detail='An admin checks it before it goes live.'"
    ) in user


async def test_adding_a_part_or_task_list_asks_in_a_popup(client):
    part = await get_page(client, "parts/new", part_no="PN9", stock_no="77")
    task_list = await get_page(client, "task-lists/new")

    assert "data-confirm='Add part {part_no}?'" in part
    assert "data-detail='It goes live for everyone straight away.'" in part
    assert "data-confirm='Add task list {number}?'" in task_list
    assert "<button type='submit'>Add Task List</button>" in task_list


async def test_a_code_differing_only_in_capitals_is_not_added_twice(client, db):
    r = await post(client, "codes/new", {"code": "e100", "confirm": "1"})

    assert "already exists" in await r.text()
    assert db.codes == []


async def get_page(client, path, **params):
    r = await client.get(
        f"/turbine-tech-assist/{path}",
        params=params,
        headers=await signed_in(client, OWNER),
    )
    return await r.text()


async def test_adding_a_part_asks_for_its_two_numbers_first(client):
    text = await get_page(client, "parts/new")

    assert "<form method='get' action='/turbine-tech-assist/parts/new'>" in text
    assert "name='part_no'" in text and "name='stock_no'" in text
    assert "type='text' name='description'" not in text and ">Next</button>" in text


async def test_a_part_number_that_exists_is_found_first_and_cannot_be_added(client):
    text = await get_page(client, "parts/new", part_no=" pn123 ", stock_no="")

    assert "<b>PN123</b> already exists." in text
    assert "href='/turbine-tech-assist/parts?q=PN123'>Open</a>" in text
    assert "href='/turbine-tech-assist/parts/1/edit'>Edit</a>" in text
    assert "Add anyway" not in text and "type='text' name='description'" not in text


async def test_a_stock_number_in_use_is_shown_but_can_be_added_anyway(client):
    text = await get_page(client, "parts/new", part_no="PN999", stock_no="998877")
    anyway = await get_page(
        client, "parts/new", part_no="PN999", stock_no="998877", anyway="1"
    )

    assert "<b>998877</b> is already used by:" in text and "YAW MOTOR" in text
    assert "anyway=1'>Add Anyway</a>" in text
    assert "type='text' name='description'" in anyway


async def test_a_new_part_goes_straight_to_its_description_and_location(client):
    text = await get_page(client, "parts/new", part_no="pn999", stock_no="55")

    assert "<b>PN999</b>" in text and "<b>55</b>" in text
    assert "<input type='hidden' name='part_no' value='PN999'>" in text
    assert "<input type='hidden' name='stock_no' value='55'>" in text
    assert "type='text' name='description'" in text and "name='location'" in text
    assert "name='part_no' value='PN999' " not in text


async def test_an_admin_can_still_edit_while_a_users_change_waits(client, site, db):
    site.codes["E100"]["pending"] = {
        "by": APPROVED,
        "at": "2026-12-21 10:00",
        "kind": "edit",
        "values": {"advice": "Mine", "parts": ""},
    }
    owner = await signed_in(client, OWNER)
    page = await (
        await client.get("/turbine-tech-assist/codes/E100", headers=owner)
    ).text()
    edit = await (
        await client.get("/turbine-tech-assist/codes/5/edit", headers=owner)
    ).text()
    user = await signed_in(client, APPROVED)
    theirs = await (
        await client.get("/turbine-tech-assist/codes/E100", headers=user)
    ).text()

    assert "A change to this is waiting for approval" in page
    assert "codes/5/edit" in page and "codes/5/edit" not in theirs
    assert "name='advice'" in edit and "Saving or removing it here declines" in edit
