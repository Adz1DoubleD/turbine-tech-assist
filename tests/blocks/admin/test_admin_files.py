import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist
import turbine_tech_assist.db as ts
from turbine_tech_assist.actions import content as content_actions
from turbine_tech_assist.actions import undo as undo_actions
from turbine_tech_assist.blocks.admin import changes
from turbine_tech_assist.settings import SETTINGS

OWNER = 1
ALERTS = "-100"
ADMIN = 5


def content_tree():
    return {
        "nodes": [
            {
                "id": 3,
                "parent_id": None,
                "type": "page",
                "title": "Safety",
                "body": "Be safe",
                "sort_order": 1,
                "edits": [],
            },
            {
                "id": 4,
                "parent_id": None,
                "type": "page",
                "title": "Map",
                "body": "The map",
                "sort_order": 2,
                "edits": [],
            },
        ],
        "attachments": [
            {
                "id": 8,
                "node_id": 4,
                "type": "photo",
                "path": "images/map.jpg",
                "file_id": "OLD",
                "file_unique_id": "U-OLD",
                "status": "saved",
            },
        ],
    }


@pytest.fixture(autouse=True)
def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(SETTINGS, "owner_id", str(OWNER))
    monkeypatch.setattr(SETTINGS, "alerts_chat_id", ALERTS)
    monkeypatch.setattr(SETTINGS, "content_items", content_tree())
    monkeypatch.setattr(SETTINGS, "files_dir", tmp_path)


@pytest.fixture
def db(monkeypatch):
    m = SimpleNamespace(added=[], files=[], removed=[], notes=[])

    async def add(parent_id, kind, title, body, user_id):
        m.added.append((parent_id, kind, title, body, user_id))
        return {
            "id": 50,
            "parent_id": parent_id,
            "type": kind,
            "title": title,
            "body": body,
            "sort_order": 9,
            "edits": [],
        }

    async def attachment_add(node_id, kind, file_id, unique_id, path, user_id):
        m.files.append((node_id, kind, file_id, unique_id, path, user_id))
        return {
            "id": 70,
            "node_id": node_id,
            "type": kind,
            "file_id": file_id,
            "file_unique_id": unique_id,
            "path": path,
            "status": "pending",
        }

    async def remove(node_id):
        m.removed.append(node_id)
        return 1

    async def notify(*args, **kwargs):
        m.notes.append((args, kwargs))

    monkeypatch.setattr(content_actions, "content_add", add)
    monkeypatch.setattr(content_actions, "attachment_add", attachment_add)
    monkeypatch.setattr(content_actions, "attachments_remove", remove)
    monkeypatch.setattr(
        content_actions, "send_notification_turbine_tech_assist", notify
    )
    return m


def make(user_id=ADMIN, in_own_bot=True):
    user = SimpleNamespace(id=user_id, username="ann", full_name="Ann")
    bot = SimpleNamespace(
        edit_message_text=AsyncMock(),
        send_message=AsyncMock(),
        send_document=AsyncMock(),
        send_photo=AsyncMock(),
    )
    context = SimpleNamespace(
        bot=bot,
        bot_data={
            "is_turbine_tech_assist": in_own_bot,
            "turbine_tech_assist_admins": {ADMIN: "ann"},
        },
        user_data={"is_admin": True},
    )
    turbine_tech_assist.application.bot = bot
    return user, context


@pytest.fixture(autouse=True)
def own_bot(monkeypatch):
    monkeypatch.setattr(turbine_tech_assist, "application", SimpleNamespace(bot=None))


async def press(data, user, context):
    query = SimpleNamespace(
        data=data,
        from_user=user,
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(
            text="screen", message_id=3, chat_id=user.id, photo=None, document=None
        ),
    )
    update = SimpleNamespace(
        callback_query=query,
        effective_user=user,
        effective_chat=SimpleNamespace(id=user.id),
    )
    await turbine_tech_assist.handle_button(update, context)
    return query


async def upload(user, context, kind="pdf", caption=None, unique="U1", size=1000):
    document = SimpleNamespace(
        file_id="F1",
        file_unique_id=unique,
        file_size=size,
        mime_type="application/pdf" if kind == "pdf" else "text/plain",
    )
    photo = [
        SimpleNamespace(file_id="small", file_unique_id="s", file_size=10),
        SimpleNamespace(file_id="F1", file_unique_id=unique, file_size=size),
    ]
    message = SimpleNamespace(
        photo=photo if kind == "photo" else None,
        document=None if kind == "photo" else document,
        caption=caption,
        entities=(),
        delete=AsyncMock(),
    )
    update = SimpleNamespace(
        message=message, effective_user=user, effective_chat=SimpleNamespace(id=user.id)
    )
    await turbine_tech_assist._file_handler(update, context)
    return context.bot.edit_message_text.await_args.kwargs


async def type_in(text, user, context):
    update = SimpleNamespace(
        message=SimpleNamespace(text=text, entities=()),
        effective_user=user,
        effective_chat=SimpleNamespace(id=user.id),
    )
    await turbine_tech_assist.handle_text_input(update, context)
    return context.bot.edit_message_text.await_args.kwargs


def buttons(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


async def new_page(user, context, title="Manual"):
    await press("turbine:content_add:in:0", user, context)
    await press("turbine:content_add:type:page", user, context)
    return await type_in(title, user, context)


@pytest.mark.asyncio
@pytest.mark.parametrize("in_own_bot,offered", [(True, True), (False, False)])
async def test_files_are_offered_only_in_the_turbine_tech_assist_bot(
    db, in_own_bot, offered
):
    user, context = make(in_own_bot=in_own_bot)

    prompt = await new_page(user, context)

    assert ("send a PDF or photo" in prompt["text"]) is offered


@pytest.mark.asyncio
async def test_admin_adds_a_page_with_a_pdf(db):
    user, context = make()
    await new_page(user, context)

    preview = await upload(user, context, caption="Read *this*")

    assert (
        preview["text"] == "👀 *Preview*\n\n*Manual*\n\nRead *this*\n\n📎 PDF attached"
    )
    await press("turbine:content_add:save", user, context)
    assert db.added == [(None, "page", "Manual", "Read *this*", ADMIN)]
    assert db.files == [(50, "document", "F1", "U1", "pdf/manual.pdf", ADMIN)]
    assert SETTINGS.content_items["attachments"][-1]["status"] == "pending"
    sent = context.bot.send_document.await_args
    assert sent.args[:2] == (ALERTS, "F1")
    assert "`pdf/manual.pdf`" in sent.kwargs["caption"]


@pytest.mark.asyncio
async def test_photo_takes_the_largest_size_and_a_free_name(db, tmp_path):
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "manual.jpg").write_bytes(b"x")
    user, context = make()
    await new_page(user, context)

    await upload(user, context, kind="photo")
    await press("turbine:content_add:save", user, context)

    assert db.files == [(50, "photo", "F1", "U1", "images/manual_2.jpg", ADMIN)]
    assert context.bot.send_photo.await_args.args[:2] == (ALERTS, "F1")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind,size,unique,caption,problem",
    [
        ("text", 10, "U1", None, "Only PDFs and photos"),
        ("pdf", 21 * 1024 * 1024, "U1", None, "over 20 MB"),
        ("pdf", 10, "U-OLD", None, "already on Map"),
        ("pdf", 10, "U1", "x" * 1020, "Keep the text to 1014 characters"),
    ],
    ids=["not-pdf", "too-big", "duplicate", "caption-too-long"],
)
async def test_bad_files_are_sent_back(db, kind, size, unique, caption, problem):
    user, context = make()
    await new_page(user, context)

    shown = await upload(
        user, context, kind=kind, size=size, unique=unique, caption=caption
    )

    assert problem in shown["text"]
    assert context.user_data["state"] == "turbine:content_add:body"


@pytest.mark.asyncio
async def test_admin_attaches_a_file_to_a_page_without_one(db):
    user, context = make()
    query = await press("turbine:content_edit:file:3", user, context)
    assert buttons(query.edit_message_text.await_args.kwargs["reply_markup"]) == [
        "turbine:content_manage:3"
    ]

    preview = await upload(user, context)
    assert preview["text"].endswith("Be safe\n\n📎 PDF attached")
    await press("turbine:content_edit:save", user, context)

    assert db.removed == []
    assert db.files == [(3, "document", "F1", "U1", "pdf/safety.pdf", ADMIN)]
    assert db.notes[0][1]["message"] == "File added"
    assert db.notes[0][1]["undo"] == "turbine:undo:file:70:0"
    assert SETTINGS.content_items["nodes"][0]["body"] == "Be safe"


@pytest.mark.asyncio
async def test_only_the_owner_replaces_a_file(db):
    user, context = make(ADMIN)

    query = await press("turbine:content_edit:file:4", user, context)

    query.answer.assert_awaited_once_with(
        "⚠️ Only the owner can replace or remove a file.", show_alert=True
    )
    assert context.user_data.get("state") is None


@pytest.mark.asyncio
async def test_owner_replaces_a_file(db):
    user, context = make(OWNER)
    query = await press("turbine:content_edit:file:4", user, context)
    assert buttons(query.edit_message_text.await_args.kwargs["reply_markup"]) == [
        "turbine:content_file_rm:4",
        "turbine:content_manage:4",
    ]

    await upload(user, context, kind="photo")
    await press("turbine:content_edit:save", user, context)

    assert db.removed == [4]
    assert [a["file_id"] for a in SETTINGS.content_items["attachments"]] == ["F1"]
    assert db.notes[0][1]["message"] == "File replaced"
    assert db.notes[0][1]["undo"] is None


@pytest.mark.asyncio
async def test_owner_removes_a_file(db):
    user, context = make(OWNER)

    query = await press("turbine:content_file_rm:4", user, context)
    assert buttons(query.edit_message_text.await_args.kwargs["reply_markup"]) == [
        "turbine:content_manage:4",
        "turbine:content_file_rm:yes:4",
    ]
    await press("turbine:content_file_rm:yes:4", user, context)

    assert db.removed == [4]
    assert SETTINGS.content_items["attachments"] == []
    assert db.notes[0][1]["message"] == "File removed"


@pytest.mark.asyncio
async def test_admins_cannot_remove_files(db):
    user, context = make(ADMIN)

    await press("turbine:content_file_rm:yes:4", user, context)

    assert db.removed == []
    assert len(SETTINGS.content_items["attachments"]) == 1


@pytest.mark.asyncio
async def test_pending_files_list_and_resend(db):
    SETTINGS.content_items["attachments"].append(
        {
            "id": 9,
            "node_id": 3,
            "type": "document",
            "path": "pdf/safety.pdf",
            "file_id": "F9",
            "file_unique_id": "U9",
            "status": "pending",
        }
    )
    user, context = make(OWNER)

    query = await press("turbine:content_files", user, context)
    args = query.edit_message_text.await_args
    assert "Pending Files* (1)" in args.args[0]
    assert "• Safety: `pdf/safety.pdf`" in args.args[0]
    assert buttons(args.kwargs["reply_markup"]) == [
        "turbine:content_files:send:9",
        "turbine:content_files:save:9",
        "turbine:admin_panel",
    ]

    query = await press("turbine:content_files:send:9", user, context)
    assert context.bot.send_document.await_args.args[:2] == (ALERTS, "F9")
    query.answer.assert_awaited_once_with("📤 Sent.")


@pytest.mark.asyncio
@pytest.mark.parametrize("who,shown", [(OWNER, ["📎 Pending Files (1)"]), (ADMIN, [])])
async def test_admin_panel_shows_pending_files_to_the_owner(who, shown):
    from turbine_tech_assist.blocks import admin

    SETTINGS.content_items["attachments"][0]["status"] = "pending"
    user, context = make(who)
    query = SimpleNamespace(answer=AsyncMock(), edit_message_text=AsyncMock())

    await admin.handle_block(
        SimpleNamespace(
            callback_query=query,
            effective_user=user,
            effective_chat=SimpleNamespace(id=1),
        ),
        context,
    )

    markup = query.edit_message_text.await_args.kwargs["reply_markup"]
    assert [
        b.text for row in markup.inline_keyboard for b in row if "Files" in b.text
    ] == shown


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "in_own_bot,on_disk,sent",
    [(True, False, "OLD"), (False, True, "path"), (False, False, None)],
    ids=["own-bot-uses-file-id", "host-uses-the-file", "host-without-the-file"],
)
async def test_which_copy_of_a_file_is_sent(tmp_path, in_own_bot, on_disk, sent):
    if on_disk:
        (tmp_path / "images").mkdir()
        (tmp_path / "images" / "map.jpg").write_bytes(b"x")
    user, context = make(9, in_own_bot)
    context.user_data["is_admin"] = False
    reply_photo = AsyncMock()
    query = SimpleNamespace(
        data="turbine:content:4",
        from_user=user,
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(
            text="screen",
            message_id=3,
            chat_id=9,
            reply_photo=reply_photo,
            delete=AsyncMock(),
        ),
    )
    update = SimpleNamespace(
        callback_query=query, effective_user=user, effective_chat=SimpleNamespace(id=9)
    )

    await turbine_tech_assist.handle_button(update, context)

    if sent is None:
        reply_photo.assert_not_awaited()
        assert "isn't available" in query.edit_message_text.await_args.args[0]
    else:
        photo = reply_photo.await_args.kwargs["photo"]
        assert photo == ("OLD" if sent == "OLD" else Path(tmp_path) / "images/map.jpg")


@pytest.mark.asyncio
async def test_files_from_non_admins_are_ignored(db):
    user, context = make(9)
    context.user_data.update(
        is_admin=False,
        state="turbine:content_add:body",
        content_draft={"parent": None, "type": "page", "title": "X"},
    )

    message = SimpleNamespace(
        photo=None,
        document=SimpleNamespace(
            file_id="F", file_unique_id="U", file_size=1, mime_type="application/pdf"
        ),
        caption=None,
        entities=(),
        delete=AsyncMock(),
    )
    await turbine_tech_assist._file_handler(
        SimpleNamespace(
            message=message, effective_user=user, effective_chat=SimpleNamespace(id=9)
        ),
        context,
    )

    message.delete.assert_not_awaited()
    assert "file" not in context.user_data["content_draft"]


@pytest.mark.asyncio
async def test_start_marks_files_that_are_now_saved(
    monkeypatch, tmp_path, make_cursor, patch_session
):
    (tmp_path / "pdf").mkdir()
    (tmp_path / "pdf" / "here.pdf").write_bytes(b"x")
    rows = [
        {
            "id": 1,
            "node_id": 3,
            "type": "document",
            "file_id": "F",
            "file_unique_id": "U",
            "path": "pdf/here.pdf",
            "status": "pending",
        },
        {
            "id": 2,
            "node_id": 3,
            "type": "document",
            "file_id": "G",
            "file_unique_id": "V",
            "path": "pdf/missing.pdf",
            "status": "pending",
        },
    ]

    class Cursor(make_cursor):
        async def _fetchone(self):
            return (
                {"value": 1}
                if self.calls[-1][0].startswith("SELECT value FROM settings")
                else {"t": 1}
            )

        async def _fetchall(self):
            sql = self.calls[-1][0]
            if "FROM attachments" in sql:
                return rows
            if "FROM content" in sql:
                return [
                    {
                        "id": 3,
                        "parent_id": None,
                        "type": "page",
                        "title": "S",
                        "body": "",
                        "sort_order": 1,
                        "edits": None,
                    }
                ]
            return []

    cur = patch_session(ts, Cursor())

    await ts.init_turbine_tech_assist_db(SimpleNamespace(bot_data={}))

    update = [c for c in cur.calls if c[0].startswith("UPDATE attachments")]
    assert update == [("UPDATE attachments SET status = 'saved' WHERE id IN (%s)", [1])]
    assert [a["status"] for a in SETTINGS.content_items["attachments"]] == [
        "saved",
        "pending",
    ]


@pytest.mark.asyncio
async def test_attachment_add_sql(make_cursor, patch_session):
    cur = patch_session(ts, make_cursor())

    saved = await ts.attachment_add(3, "photo", "F", "U", "images/x.jpg", 5)

    sql, params = cur.execute.call_args.args
    assert sql.startswith("INSERT INTO attachments")
    assert params == (3, "photo", "F", "U", "images/x.jpg", 5)
    assert saved["status"] == "pending" and saved["id"] == 7
    assert json.dumps(saved)


@pytest.mark.asyncio
@pytest.mark.parametrize("on_disk", [True, False])
async def test_a_rejected_file_id_falls_back_to_the_saved_file(
    monkeypatch, tmp_path, on_disk
):
    from unittest.mock import MagicMock

    from telegram.error import BadRequest

    if on_disk:
        (tmp_path / "images").mkdir()
        (tmp_path / "images" / "map.jpg").write_bytes(b"x")
    reported = MagicMock()
    monkeypatch.setattr(turbine_tech_assist.sentry_sdk, "capture_message", reported)
    user, context = make(9)
    context.user_data["is_admin"] = False
    sent = []

    async def reply_photo(**kwargs):
        sent.append(kwargs["photo"])
        if kwargs["photo"] == "OLD":
            raise BadRequest("Wrong file identifier/http url specified")

    query = SimpleNamespace(
        data="turbine:content:4",
        from_user=user,
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(
            text="screen",
            message_id=3,
            chat_id=9,
            reply_photo=reply_photo,
            delete=AsyncMock(),
        ),
    )
    update = SimpleNamespace(
        callback_query=query, effective_user=user, effective_chat=SimpleNamespace(id=9)
    )

    if on_disk:
        await turbine_tech_assist.handle_button(update, context)
        assert sent == ["OLD", Path(tmp_path) / "images/map.jpg"]
        assert "file id rejected" in reported.call_args.args[0]
    else:
        with pytest.raises(BadRequest):
            await turbine_tech_assist.handle_button(update, context)
        assert sent == ["OLD"]


async def press_undo(user, data="turbine:undo:file:8:0"):
    query = SimpleNamespace(
        data=data,
        from_user=user,
        answer=AsyncMock(),
        edit_message_reply_markup=AsyncMock(),
    )
    await changes.button_undo(
        SimpleNamespace(callback_query=query), SimpleNamespace(bot_data={})
    )
    return query


@pytest.fixture
def undo_db(monkeypatch):
    m = SimpleNamespace(removed=[], notes=[])

    async def remove(node_id):
        m.removed.append(node_id)
        return 1

    async def notify(*args, **kwargs):
        m.notes.append((args, kwargs))

    monkeypatch.setattr(undo_actions, "attachments_remove", remove)
    monkeypatch.setattr(undo_actions, "send_notification_turbine_tech_assist", notify)
    return m


@pytest.mark.asyncio
async def test_owner_undoes_a_file_an_admin_added(undo_db):
    user, _ = make(OWNER)

    query = await press_undo(user)

    assert undo_db.removed == [4]
    assert SETTINGS.content_items["attachments"] == []
    assert undo_db.notes[0][0][1:] == ("content_edited", "Map")
    assert undo_db.notes[0][1]["message"] == "File removed (undone)"
    query.answer.assert_awaited_once_with(
        "↩️ Undone. The file is off the page.", show_alert=True
    )
    markup = query.edit_message_reply_markup.await_args.args[0]
    assert buttons(markup) == ["cancel"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data,extra",
    [
        ("turbine:undo:file:99:0", None),
        (
            "turbine:undo:file:8:0",
            {"id": 9, "node_id": 4, "type": "photo", "path": "images/new.jpg"},
        ),
    ],
    ids=["already-removed", "replaced-since"],
)
async def test_file_undo_refuses_when_things_changed(undo_db, data, extra):
    if extra:
        SETTINGS.content_items["attachments"].append(extra)
    user, _ = make(OWNER)

    query = await press_undo(user, data)

    assert undo_db.removed == []
    assert "can't be undone" in query.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_only_the_owner_undoes_a_file(undo_db):
    user, _ = make(ADMIN)

    query = await press_undo(user)

    assert undo_db.removed == []
    assert len(SETTINGS.content_items["attachments"]) == 1
    query.answer.assert_awaited_once_with(
        "⚠️ Only the owner can do that.", show_alert=True
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("works", [True, False], ids=["stored", "r2-down"])
async def test_with_r2_a_file_is_stored_straight_away(db, monkeypatch, works):
    monkeypatch.setattr(SETTINGS, "r2_bucket", "files")
    stored, statuses = [], []

    async def r2(method, key, data=b"", kind=""):
        stored.append((method, key, data, kind))
        return b"ok" if works else None

    async def attachment_status(attachment_id, status):
        statuses.append((attachment_id, status))

    monkeypatch.setattr(content_actions, "r2", r2)
    monkeypatch.setattr(content_actions, "attachment_status", attachment_status)
    user, context = make()
    download = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=b"%PDF"))
    context.bot.get_file = AsyncMock(return_value=download)

    await press("turbine:content_edit:file:3", user, context)
    await upload(user, context)
    await press("turbine:content_edit:save", user, context)

    assert stored == [("PUT", "pdf/safety.pdf", b"%PDF", "application/pdf")]
    assert statuses == ([(70, "saved")] if works else [])
    assert SETTINGS.content_items["attachments"][-1]["status"] == (
        "saved" if works else "pending"
    )
    assert context.bot.send_document.await_count == (0 if works else 1)
