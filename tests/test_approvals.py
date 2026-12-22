from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist.actions.approvals as approvals
import turbine_tech_assist.actions.codes as codes
import turbine_tech_assist.actions.content as content
import turbine_tech_assist.actions.publish as publish
import turbine_tech_assist.actions.undo as undo
from site_setup import signed_in
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA

JACK = SimpleNamespace(id=1111, full_name="Jack Smith", username=None)
SAM = SimpleNamespace(id=3333, full_name="Sam Jones", username=None)
OWNER = SimpleNamespace(id=9999, full_name="Adam", username=None)


@pytest.fixture
def db(monkeypatch):
    told: list[tuple] = []
    ids = iter(range(100, 1000))

    async def notes_add(kind, text, path="", undo_ref=None, user_id=None, by_id=None):
        told.append((kind, text, user_id, by_id, undo_ref))
        return next(ids)

    async def content_add(parent_id, kind, title, body, user_id, status="live"):
        return {
            "id": next(ids),
            "parent_id": parent_id,
            "type": kind,
            "title": title,
            "body": body,
            "added_by": user_id,
            "edits": [],
        }

    async def attachment_add(node_id, kind, path, user_id, status="saved"):
        return {
            "id": next(ids),
            "node_id": node_id,
            "type": kind,
            "path": path,
            "status": status,
            "added_by": user_id,
        }

    async def fault_code_add(**kwargs):
        return next(ids)

    monkeypatch.setattr(approvals, "notes_add", notes_add)
    monkeypatch.setattr(approvals, "push_note", AsyncMock())
    for module, names in (
        (approvals, ("notes_drop", "pending_set", "waiting_delete", "r2")),
        (publish, ("status_set", "pending_set", "attachments_remove")),
        (codes, ("delete_entry", "waiting_update")),
        (content, ("content_delete", "content_update", "attachments_remove")),
        (undo, ("fault_code_add", "mark_undo")),
    ):
        for name in names:
            monkeypatch.setattr(module, name, AsyncMock(return_value=True))
    monkeypatch.setattr(codes, "fault_code_add", fault_code_add)
    monkeypatch.setattr(content, "content_add", content_add)
    monkeypatch.setattr(content, "attachment_add", attachment_add)
    monkeypatch.setattr(content, "r2", AsyncMock(return_value=b""))
    monkeypatch.setattr(SETTINGS, "owner_id", str(OWNER.id))
    monkeypatch.setattr(SETTINGS, "r2_bucket", "bucket")
    monkeypatch.setattr(SETTINGS, "files_dir", None)
    DATA.clear()
    DATA.admins = {SAM.id: SAM.full_name}
    DATA.names = {JACK.id: JACK.full_name, SAM.id: SAM.full_name, OWNER.id: "Adam"}
    DATA.content_loaded = True
    return told


def only(kind: str, told: list[tuple]) -> list[tuple]:
    return [t for t in told if t[0] == kind]


@pytest.mark.asyncio
async def test_a_users_new_code_is_hidden_until_an_admin_approves_it(db):
    entry, message = await codes.add_code(JACK, "E1", "Reset", "Fuse")

    assert message.startswith("⏳") and "E1" not in DATA.codes
    assert DATA.submissions() == 1
    asked = only("waiting", db)
    assert {t[2] for t in asked} == {SAM.id, OWNER.id}
    assert all(t[4] == f"new:code:{entry['id']}" for t in asked)

    submission = approvals.queue()[0]
    assert (
        await approvals.decide(
            SAM, submission["ref"], approvals.stamp(submission), True
        )
        == "✅ Approved · Fault code E1"
    )
    assert DATA.codes["E1"]["added_by"] == JACK.id
    assert DATA.waiting == [] and DATA.submissions() == 0
    ((_, text, user_id, _, _),) = only("decision", db)
    assert (text, user_id) == ("Approved: Fault code E1", JACK.id)


@pytest.mark.asyncio
async def test_a_waiting_code_holds_its_number_for_everyone(db):
    await codes.add_code(JACK, "E1", "", "")

    _, message = await codes.add_code(SAM, "e1", "", "")

    assert message == "⏳ Fault code e1 is already waiting for approval."


@pytest.mark.asyncio
async def test_nobody_decides_on_their_own_submission(db):
    await codes.add_code(JACK, "E1", "", "")
    DATA.admins[JACK.id] = JACK.full_name
    submission = approvals.queue()[0]

    assert (
        await approvals.decide(
            JACK, submission["ref"], approvals.stamp(submission), True
        )
        == "⚠️ You can't approve or decline your own."
    )


@pytest.mark.asyncio
async def test_a_decline_needs_a_reason_and_tells_the_sender_why(db):
    await codes.add_code(JACK, "E1", "", "")
    submission = approvals.queue()[0]
    seen = approvals.stamp(submission)

    assert await approvals.decide(SAM, submission["ref"], seen, False) == (
        "⚠️ Say why, so they know."
    )
    assert (
        await approvals.decide(SAM, submission["ref"], seen, False, "Same as E2")
        == "✅ Declined · Fault code E1"
    )
    assert DATA.waiting == [] and "E1" not in DATA.codes
    ((_, text, user_id, _, _),) = only("decision", db)
    assert (text, user_id) == ("Declined: Fault code E1\n\nWhy: Same as E2", JACK.id)


@pytest.mark.asyncio
async def test_a_change_made_after_the_admin_opened_it_has_to_be_looked_at_again(db):
    entry, _ = await codes.add_code(JACK, "E1", "Old", "")
    submission = approvals.queue()[0]
    seen = approvals.stamp(submission)
    waiting = approvals.new("code", entry["id"])

    await codes.change_code(JACK, waiting, "New", "")

    assert "changed this since you opened it" in await approvals.decide(
        SAM, submission["ref"], seen, True
    )
    assert "E1" not in DATA.codes


@pytest.mark.asyncio
async def test_a_users_edit_waits_and_is_credited_to_them_once_approved(db):
    DATA.codes = {
        "E1": {"id": 5, "code": "E1", "advice": "Old", "parts": "", "edits": []}
    }

    saved, message = await codes.change_code(JACK, DATA.codes["E1"], "New", "")

    assert saved and message.startswith("⏳") and DATA.codes["E1"]["advice"] == "Old"
    _, again = await codes.change_code(JACK, DATA.codes["E1"], "Newer", "")
    assert again == "⏳ A change to this is already waiting for approval."

    submission = approvals.queue()[0]
    assert submission["what"] == "edit"
    await approvals.decide(SAM, submission["ref"], approvals.stamp(submission), True)
    assert DATA.codes["E1"]["advice"] == "New" and not DATA.codes["E1"]["pending"]
    assert DATA.codes["E1"]["edits"][-1]["by"] == JACK.id
    assert only("decision", db)[0][1] == "Approved: your edit of Fault code E1"


@pytest.mark.asyncio
async def test_an_admins_own_change_declines_a_users_waiting_edit(db):
    DATA.codes = {
        "E1": {"id": 5, "code": "E1", "advice": "Old", "parts": "", "edits": []}
    }
    await codes.change_code(JACK, DATA.codes["E1"], "Jack's", "")

    await codes.change_code(SAM, DATA.codes["E1"], "Sam's", "")

    assert DATA.codes["E1"]["advice"] == "Sam's" and not DATA.codes["E1"]["pending"]
    assert approvals.queue() == []
    ((_, text, user_id, _, _),) = only("decision", db)
    assert user_id == JACK.id and "The entry changed since you edited it." in text


@pytest.mark.asyncio
async def test_only_admins_remove_and_nothing_waits(db):
    DATA.codes = {"E1": {"id": 5, "code": "E1", "advice": "", "parts": "", "edits": []}}

    assert await codes.remove_code(JACK, DATA.codes["E1"]) == (
        "⚠️ Only admins can remove things."
    )
    assert "E1" in DATA.codes and approvals.queue() == []


@pytest.mark.asyncio
async def test_a_new_folder_and_everything_in_it_is_one_submission(db):
    folder, _ = await content.add_item(JACK, None, "folder", "Gearbox")
    inner, _ = await content.add_item(JACK, folder["id"], "folder", "Oil Changes")
    page, message = await content.add_item(
        JACK,
        inner["id"],
        "page",
        "Draining",
        "Open the valve",
        {"type": "photo", "data": b"x"},
    )

    assert message.startswith("⏳")
    assert len(only("waiting", db)) == 2
    assert DATA.submissions() == 1
    (submission,) = approvals.queue()
    assert len(submission["rows"]) == 4 and DATA.content == []

    await approvals.decide(SAM, submission["ref"], approvals.stamp(submission), True)

    assert {n["title"] for n in DATA.content} == {"Gearbox", "Oil Changes", "Draining"}
    assert [a["node_id"] for a in DATA.attachments] == [page["id"]]
    assert DATA.waiting == []
    assert only("decision", db)[0][1] == "Approved: Folder Gearbox"


@pytest.mark.asyncio
async def test_nobody_else_can_build_inside_a_waiting_folder(db):
    folder, _ = await content.add_item(JACK, None, "folder", "Gearbox")
    other = SimpleNamespace(id=4444, full_name="Ann Lee", username=None)

    node, message = await content.add_item(other, folder["id"], "page", "Mine")
    assert node is None and message == "⚠️ Pick a folder."
    node, message = await content.add_item(SAM, folder["id"], "page", "Admin's")
    assert node is None and message == "⚠️ Pick a folder."


@pytest.mark.asyncio
async def test_a_waiting_title_is_kept_for_its_folder(db):
    await content.add_item(JACK, None, "page", "Torque Values")

    node, message = await content.add_item(SAM, None, "page", "Torque values")

    assert node is None
    assert (
        message
        == "⚠️ A page called Torque Values is waiting for approval in this folder."
    )


@pytest.mark.asyncio
async def test_removing_a_folder_declines_what_waits_inside_it(db):
    DATA.content = [
        {"id": 1, "parent_id": None, "type": "folder", "title": "Gearbox", "edits": []}
    ]
    await content.add_item(JACK, 1, "page", "Draining")

    assert (await content.remove_item(SAM, DATA.content[0])).startswith("✅")

    assert DATA.waiting == [] and DATA.content == []
    ((_, text, user_id, _, _),) = only("decision", db)
    assert user_id == JACK.id
    assert text == "Declined: Page Gearbox › Draining\n\nWhy: Gearbox was removed."


@pytest.mark.asyncio
async def test_removing_a_page_declines_a_waiting_edit_by_its_name(db):
    DATA.content = [
        {"id": 1, "parent_id": None, "type": "folder", "title": "Gearbox", "edits": []},
        {"id": 2, "parent_id": 1, "type": "page", "title": "Oil", "edits": []},
    ]
    await content.change_item(JACK, DATA.content[1], {"title": "Oil Change"})

    assert (await content.remove_item(SAM, DATA.content[1])).startswith("✅")

    ((_, text, _, _, _),) = only("decision", db)
    assert text == (
        "Declined: your edit of Page Gearbox › Oil\n\nWhy: The page was removed."
    )


@pytest.mark.asyncio
async def test_twenty_waiting_submissions_is_the_most(db):
    for n in range(approvals.LIMIT):
        await codes.add_code(JACK, f"E{n}", "", "")

    entry, message = await codes.add_code(JACK, "E99", "", "")

    assert entry is None and "20 things waiting" in message


@pytest.mark.asyncio
async def test_the_sender_can_withdraw_and_the_admins_are_cleared(db):
    await codes.add_code(JACK, "E1", "", "")
    ref = approvals.queue()[0]["ref"]

    assert await approvals.withdraw(SAM, ref) == "ℹ️ That isn't waiting any more."
    assert await approvals.withdraw(JACK, ref) == "✅ Withdrawn."

    assert DATA.waiting == []
    approvals.notes_drop.assert_awaited_with(ref)


@pytest.mark.asyncio
async def test_a_second_admin_finds_it_already_dealt_with(db):
    await codes.add_code(JACK, "E1", "", "")
    submission = approvals.queue()[0]
    seen = approvals.stamp(submission)
    await approvals.decide(SAM, submission["ref"], seen, True)

    assert await approvals.decide(OWNER, submission["ref"], seen, True) == (
        "ℹ️ Someone has already dealt with that."
    )


@pytest.mark.asyncio
async def test_any_admin_can_undo_an_edit_and_the_undo_isnt_counted(db):
    DATA.codes = {
        "E1": {
            "id": 5,
            "code": "E1",
            "advice": "New",
            "parts": "",
            "edits": [{"by": JACK.id, "changes": {"advice": ["Old", "New"]}}],
        }
    }

    assert await undo.undo_change(JACK, "code:5:0") == "⚠️ Only admins can do that."
    assert await undo.undo_change(SAM, "code:5:0") == "✅ Undone."

    assert DATA.codes["E1"]["advice"] == "Old"
    assert DATA.codes["E1"]["edits"][-1]["undo"] is True
    undo.mark_undo.assert_awaited_once_with("code", 5)


@pytest.mark.asyncio
async def test_waiting_items_show_nowhere_but_to_their_sender(client, site):
    site.waiting = [
        {
            "kind": "code",
            "id": 70,
            "code": "E900",
            "advice": "Secret",
            "parts": "",
            "added_by": 1111,
            "pending": None,
        },
        {
            "kind": "library",
            "id": 71,
            "parent_id": None,
            "type": "page",
            "title": "Hidden Page",
            "body": "",
            "added_by": 1111,
            "pending": None,
        },
        {
            "kind": "file",
            "id": 72,
            "node_id": 2,
            "type": "photo",
            "path": "images/pump.jpg",
            "added_by": 1111,
        },
    ]
    other = await signed_in(client, user_id=4444, name="Ann Lee")
    site.approved.add(4444)

    for path in ("codes?q=E900", "search?q=E900", "search?q=Hidden", ""):
        text = await (
            await client.get(f"/turbine-tech-assist/{path}", headers=other)
        ).text()
        assert "Secret" not in text
        assert "Hidden Page" not in text
    for path in ("codes/E900", "library/hidden-page", "files/72", "codes/70/edit"):
        assert (
            await client.get(f"/turbine-tech-assist/{path}", headers=other)
        ).status == 404

    jack = await signed_in(client, user_id=1111, name="Jack Smith")
    assert (
        await client.get("/turbine-tech-assist/files/72", headers=jack)
    ).status == 200
    assert (
        await client.get("/turbine-tech-assist/codes/70/edit", headers=jack)
    ).status == 200
