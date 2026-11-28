from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import FormData
from web_setup import APPROVED, form_token, signed_in

import turbine_tech_assist
from turbine_tech_assist.actions import content as content_actions
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.web import content as web_content

OWNER = 9999
ADMIN = 4444


@pytest.fixture
def db(monkeypatch, site):
    site["turbine_tech_assist_admins"][ADMIN] = "admin"
    m = SimpleNamespace(
        added=[], updated=[], deleted=[], attached=[], notes=[], saved=[]
    )

    async def node_add(parent, kind, title, body, user_id):
        node = {
            "id": 50 + len(m.added),
            "parent_id": parent,
            "type": kind,
            "title": title,
            "body": body,
            "sort_order": 9,
        }
        m.added.append(node)
        return node

    async def node_update(node_id, field, value, *args):
        m.updated.append((node_id, field, value))
        return True

    async def node_delete(node_id):
        m.deleted.append(node_id)
        return True

    async def attachment_add(node_id, kind, file_id, unique_id, path, user_id):
        m.attached.append((node_id, kind, file_id, path))
        return {
            "id": 70,
            "node_id": node_id,
            "type": kind,
            "path": path,
            "status": "pending",
        }

    async def notify(*args, **kwargs):
        m.notes.append((args, kwargs))

    async def save(attachment):
        m.saved.append(attachment["id"])
        return "💾 Saved to the repo."

    sent = SimpleNamespace(
        document=SimpleNamespace(file_id="DOC", file_unique_id="UDOC"),
        edit_reply_markup=AsyncMock(),
    )
    bot = turbine_tech_assist.application.bot
    bot.send_document = AsyncMock(return_value=sent)
    m.sent = sent
    monkeypatch.setattr(content_actions, "content_add", node_add)
    monkeypatch.setattr(content_actions, "content_update", node_update)
    monkeypatch.setattr(content_actions, "content_delete", node_delete)
    monkeypatch.setattr(content_actions, "attachment_add", attachment_add)
    monkeypatch.setattr(
        content_actions, "attachments_remove", AsyncMock(return_value=1)
    )
    monkeypatch.setattr(
        content_actions, "send_notification_turbine_tech_assist", notify
    )
    monkeypatch.setattr(web_content, "save_file", save)
    monkeypatch.setattr(
        content_actions, "local_now", lambda: SimpleNamespace(strftime=lambda f: "NOW")
    )
    return m


async def post(client, path, data, user_id=OWNER):
    headers = await signed_in(client, user_id)
    form = FormData()
    form.add_field("csrf", await form_token(client, headers))
    for key, value in data.items():
        if isinstance(value, tuple):
            name, content, kind = value
            form.add_field(key, content, filename=name, content_type=kind)
        else:
            form.add_field(key, value)
    return await client.post(f"/turbine-tech-assist/{path}", data=form, headers=headers)


async def test_adding_a_page_inside_a_folder(client, db):
    r = await post(
        client,
        "content/new?parent=1",
        {"kind": "page", "title": "Filters", "body": "*Swap* them"},
    )

    text = await r.text()
    assert r.url.path == "/turbine-tech-assist/content/50"
    assert "✅ Added · Gearbox › Filters" in text
    assert "<b>Swap</b> them" in text
    assert db.notes[0][0][1:] == ("content_added", "Gearbox › Filters")


async def test_a_title_already_there_is_refused(client, db):
    r = await post(
        client, "content/new?parent=1", {"kind": "page", "title": "oil change"}
    )

    assert "already there" in await r.text()
    assert db.added == []


async def test_a_page_can_be_added_with_a_pdf(client, db):
    r = await post(
        client,
        "content/new?parent=0",
        {
            "kind": "page",
            "title": "Manual",
            "file": ("m.pdf", b"%PDF-1", "application/pdf"),
        },
    )

    assert "✅ Added · Manual" in await r.text()
    sent = turbine_tech_assist.application.bot.send_document.await_args
    assert sent.args[0] == SETTINGS.alerts_chat_id
    assert sent.args[1].getvalue() == b"%PDF-1"
    assert db.attached == [(50, "document", "DOC", "pdf/manual.pdf")]
    assert "content_files:save:70" in str(db.sent.edit_reply_markup.await_args)


async def test_only_pdfs_and_photos_can_be_uploaded(client, db):
    r = await post(
        client,
        "content/new?parent=0",
        {"kind": "page", "title": "Notes", "file": ("a.txt", b"hi", "text/plain")},
    )

    assert "Only PDFs and photos" in await r.text()
    assert db.added == []


async def test_editing_a_page_saves_title_and_text(client, site, db):
    r = await post(
        client, "content/2/edit", {"title": "Oil swap", "body": "New text"}, ADMIN
    )

    assert "✅ Saved · Gearbox › Oil swap" in await r.text()
    assert db.updated == [(2, "title", "Oil swap"), (2, "body", "New text")]
    assert db.notes[0][1]["undo"] == "turbine:undo:content:2:0"


async def test_only_the_owner_can_replace_a_file(client, db):
    admin = await (
        await client.get(
            "/turbine-tech-assist/content/2/edit",
            headers=await signed_in(client, ADMIN),
        )
    ).text()
    owner = await (
        await client.get(
            "/turbine-tech-assist/content/2/edit",
            headers=await signed_in(client, OWNER),
        )
    ).text()
    r = await post(
        client,
        "content/2/edit",
        {
            "title": "Oil change",
            "body": "",
            "file": ("n.pdf", b"%PDF", "application/pdf"),
        },
        ADMIN,
    )

    assert "Only the owner can replace" in admin
    assert "name='remove_file'" in owner
    assert "Only the owner can replace or remove a file." in await r.text()
    assert db.attached == []


async def test_the_owner_removes_a_file(client, site, db):
    r = await post(
        client,
        "content/2/edit",
        {"title": "Oil change", "body": "", "remove_file": "1"},
    )

    assert "✅ File removed · Gearbox › Oil change" in await r.text()
    assert all(a["node_id"] != 2 for a in SETTINGS.content_items["attachments"])


async def test_a_folder_with_pages_in_it_is_not_deleted(client, db):
    r = await post(client, "content/1/remove", {})

    assert "has pages in it" in await r.text()
    assert db.deleted == []


async def test_the_owner_deletes_a_page_and_goes_back_up(client, db):
    r = await post(client, "content/2/remove", {})

    assert r.url.path == "/turbine-tech-assist/content/1"
    assert "✅ Deleted · Gearbox › Oil change" in await r.text()
    assert db.deleted == [2]


async def test_the_owner_saves_pending_files(client, db):
    SETTINGS.content_items["attachments"][0]["status"] = "pending"

    page = await (
        await client.get(
            "/turbine-tech-assist/pending-files", headers=await signed_in(client, OWNER)
        )
    ).text()
    r = await post(client, "pending-files/10", {})

    assert "Gearbox › Oil change" in page
    assert "💾 Saved to the repo." in await r.text()
    assert db.saved == [10]


@pytest.mark.parametrize(
    "path", ["content/new?parent=1", "content/2/edit", "content/2/remove"]
)
async def test_people_who_are_not_admins_are_turned_away(client, db, path):
    r = await post(client, path, {"title": "X"}, APPROVED)

    assert r.status == 403
    assert db.added == db.updated == db.deleted == []


async def test_only_the_owner_sees_pending_files(client, db):
    r = await client.get(
        "/turbine-tech-assist/pending-files", headers=await signed_in(client, ADMIN)
    )

    assert r.status == 403
