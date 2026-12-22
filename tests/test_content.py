from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import FormData

from site_setup import APPROVED, form_token, signed_in
from turbine_tech_assist.actions import content as content_actions
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA

OWNER = 9999
ADMIN = 4444


@pytest.fixture
def db(monkeypatch, site):
    site.admins[ADMIN] = "admin"
    m = SimpleNamespace(added=[], updated=[], deleted=[], attached=[], stored=[])

    async def node_add(parent, kind, title, body, user_id, status="live"):
        node = {
            "id": 50 + len(m.added),
            "parent_id": parent,
            "type": kind,
            "title": title,
            "body": body,
            "sort_order": 9,
            "added_by": user_id,
            "status": status,
        }
        m.added.append(node)
        return node

    async def node_update(node_id, field, value, *args):
        m.updated.append((node_id, field, value))
        return True

    async def node_delete(node_id):
        m.deleted.append(node_id)
        return True

    async def attachment_add(node_id, kind, path, user_id, status="saved"):
        m.attached.append((node_id, kind, path, status))
        return {
            "id": 70,
            "node_id": node_id,
            "type": kind,
            "path": path,
            "status": status,
            "added_by": user_id,
        }

    async def r2(method, key, data=b"", kind=""):
        m.stored.append((method, key, data, kind))
        return b"ok"

    monkeypatch.setattr(SETTINGS, "r2_bucket", "files")
    monkeypatch.setattr(content_actions, "r2", r2)
    monkeypatch.setattr(content_actions, "content_add", node_add)
    monkeypatch.setattr(content_actions, "content_update", node_update)
    monkeypatch.setattr(content_actions, "content_delete", node_delete)
    monkeypatch.setattr(content_actions, "attachment_add", attachment_add)
    monkeypatch.setattr(
        content_actions, "attachments_remove", AsyncMock(return_value=1)
    )
    monkeypatch.setattr(content_actions, "waiting_update", AsyncMock())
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
        "library/new?parent=1",
        {"kind": "page", "title": "Filters", "body": "*Swap* them"},
    )

    text = await r.text()
    assert r.url.path == "/turbine-tech-assist/library/gearbox/filters"
    assert "</svg>Added · Gearbox › Filters" in text
    assert "<b>Swap</b> them" in text
    assert db.added[0]["status"] == "live"


async def test_titled_lists_show_as_headings_and_bullets(client, db):
    r = await post(
        client,
        "library/new?parent=1",
        {
            "kind": "page",
            "title": "Limits",
            "body": "Read first.\n\n*Yaw*\n*Rotor Lock*\n├ Mean ≤ 18 m/s\n"
            "└ Peak ≤ 25 m/s\n\nCodes:\nA - Alert\n-0.5",
        },
    )

    text = await r.text()
    assert db.added[0]["body"] == (
        "Read first.\n\n*Yaw*\n\n*Rotor Lock*\n- Mean ≤ 18 m/s\n- Peak ≤ 25 m/s"
        "\n\n*Codes*\n- A - Alert\n- -0.5"
    )
    assert "<section><div class='text'>Read first.</div></section>" in text
    assert "<section><h2><b>Yaw</b></h2></section>" in text
    assert (
        "<section><h3><b>Rotor Lock</b></h3><ul><li>Mean ≤ 18 m/s</li>"
        "<li>Peak ≤ 25 m/s</li></ul></section>"
    ) in text
    assert (
        "<section><h3><b>Codes</b></h3><ul><li>A - Alert</li><li>-0.5</li></ul>"
        "</section>"
    ) in text


async def test_a_title_already_there_is_refused(client, db):
    r = await post(
        client, "library/new?parent=1", {"kind": "page", "title": "oil change"}
    )

    assert "is already in this folder" in await r.text()
    assert db.added == []


async def test_a_page_can_be_added_with_a_pdf(client, db):
    r = await post(
        client,
        "library/new?parent=0",
        {
            "kind": "page",
            "title": "Manual",
            "file": ("m.pdf", b"%PDF-1", "application/pdf"),
        },
    )

    assert "</svg>Added · Manual" in await r.text()
    assert db.stored == [("PUT", "pdf/manual.pdf", b"%PDF-1", "application/pdf")]
    assert db.attached == [(50, "document", "pdf/manual.pdf", "saved")]
    assert DATA.attachments[-1]["status"] == "saved"


async def test_only_pdfs_and_photos_can_be_uploaded(client, db):
    r = await post(
        client,
        "library/new?parent=0",
        {"kind": "page", "title": "Notes", "file": ("a.txt", b"hi", "text/plain")},
    )

    assert "Only PDFs and photos" in await r.text()
    assert db.added == []


async def test_editing_a_page_saves_title_and_text(client, site, db):
    r = await post(
        client, "library/2/edit", {"title": "Oil swap", "body": "New text"}, ADMIN
    )

    assert "</svg>Saved · Gearbox › Oil swap" in await r.text()
    assert db.updated == [(2, "title", "Oil swap"), (2, "body", "New text")]
    assert [e["changes"] for e in site.content[1]["edits"]] == [
        {"title": ["Oil change", "Oil swap"]},
        {"body": ["Use *new* oil, see [manual](https://example.com/m)", "New text"]},
    ]


async def test_admins_replace_a_file_and_users_send_one_for_approval(client, site, db):
    admin = await (
        await client.get(
            "/turbine-tech-assist/library/2/edit",
            headers=await signed_in(client, ADMIN),
        )
    ).text()
    user = await (
        await client.get(
            "/turbine-tech-assist/library/2/edit",
            headers=await signed_in(client, APPROVED),
        )
    ).text()
    replaced = await post(
        client,
        "library/2/edit",
        {"title": "Oil change", "file": ("n.pdf", b"%PDF", "application/pdf")},
        ADMIN,
    )
    sent = await post(
        client,
        "library/2/edit",
        {"title": "Oil change", "file": ("u.pdf", b"%PDF", "application/pdf")},
        APPROVED,
    )

    assert "name='remove_file'" in admin and "name='remove_file'" not in user
    assert "Saved · Gearbox › Oil change" in await replaced.text()
    assert "Sent for approval" in await sent.text()
    assert db.attached[0][3] == "saved" and db.attached[1][3] == "waiting"
    assert [w["kind"] for w in site.waiting] == ["file"]


async def test_an_admin_removes_a_file(client, site, db):
    r = await post(
        client,
        "library/2/edit",
        {"title": "Oil change", "remove_file": "1"},
        ADMIN,
    )

    assert "✅ File removed · Gearbox › Oil change" in await r.text()
    assert all(a["node_id"] != 2 for a in DATA.attachments)


async def test_a_folder_with_pages_in_it_is_not_deleted(client, db):
    r = await post(client, "library/1/remove", {})

    assert "has pages in it" in await r.text()
    assert db.deleted == []


async def test_an_admin_deletes_a_page_and_goes_back_up(client, db):
    r = await post(client, "library/2/remove", {}, ADMIN)

    assert r.url.path == "/turbine-tech-assist/library/gearbox"
    assert "</svg>Removed · Gearbox › Oil change" in await r.text()
    assert db.deleted == [2]


async def test_a_users_new_page_waits_for_an_admin(client, site, db):
    r = await post(
        client, "library/new?parent=1", {"kind": "page", "title": "Filters"}, APPROVED
    )

    assert r.url.path == "/turbine-tech-assist/waiting"
    assert db.added[0]["status"] == "waiting"
    assert all(n["title"] != "Filters" for n in site.content)
    assert [w["title"] for w in site.waiting] == ["Filters"]


@pytest.mark.parametrize(
    "path,data",
    [
        ("library/2/edit", {"title": "Oil swap"}),
        ("library/2/move", {"parent": "0"}),
    ],
)
async def test_a_users_change_to_a_page_waits_for_an_admin(
    client, site, db, path, data
):
    r = await post(client, path, data, APPROVED)

    assert "Sent for approval" in await r.text()
    assert db.updated == db.deleted == []
    assert site.content[1]["pending"]["values"]


async def test_users_cant_remove_a_page_or_its_file(client, site, db):
    page = await post(client, "library/2/remove", {}, APPROVED)
    file = await post(
        client, "library/2/edit", {"title": "Oil change", "remove_file": "1"}, APPROVED
    )

    assert "Only admins can remove things." in await page.text()
    assert "Only admins can remove things." in await file.text()
    assert db.deleted == []
    assert any(a["node_id"] == 2 for a in DATA.attachments)


def test_a_title_can_use_any_characters():
    from turbine_tech_assist.actions.content import title_problem

    assert title_problem(None, "Pitch_motor [A] *new*") is None


async def test_adding_asks_where_and_the_title_and_checks_it_first(client, db):
    headers = await signed_in(client, ADMIN)

    async def page(path):
        return await (
            await client.get(f"/turbine-tech-assist/{path}", headers=headers)
        ).text()

    where = await page("library/new")
    title_step = await page("library/new?parent=1")
    exact = await page("library/new?parent=1&title=Oil+Change")
    similar = await page("library/new?parent=0&title=Oil+changes")
    carry_on = await page("library/new?parent=0&title=Oil+changes&sure=1")
    fresh = await page("library/new?parent=0&title=Hydraulics")
    reserved = await page("library/new?parent=0&title=New")

    assert "<option value='0' selected>Homepage</option>" in where
    assert "<option value='1'>Gearbox</option>" in where and "name='title'" in where
    assert "<option value='1' selected>Gearbox</option>" in title_step
    assert "A library page called Oil change is already in this folder." in exact
    assert "href='/turbine-tech-assist/library/gearbox/oil-change'>Open It" in exact
    assert "name='body'" not in exact and "Carry On" not in exact
    assert "already has something like <b>Oil changes</b>" in similar
    assert "library/gearbox/oil-change'><span>Oil change" in similar
    assert "In Gearbox</span>" in similar and ">Carry On</a>" in similar
    assert "name='body'" not in similar
    assert "Title: <b>Oil changes</b>" in carry_on and "name='body'" in carry_on
    assert "name='body'" in fresh and "already has something like" not in fresh
    assert (
        "data-confirm='Add &quot;Hydraulics&quot; to the homepage?' "
        "data-yes='Yes, Add' data-detail='It goes live for everyone straight away.' "
        "data-safe "
    ) in fresh
    assert "<button type='submit'>Add</button>" in fresh
    assert "Choose a title with other words in it." in reserved

    r = await post(
        client,
        "library/new?parent=0",
        {"title": "Hydraulics", "kind": "page", "body": "Check the oil"},
        ADMIN,
    )

    assert r.url.path == "/turbine-tech-assist/library/hydraulics"
    assert db.added[-1]["title"] == "Hydraulics"


async def test_renaming_to_a_name_already_in_the_folder_stays_on_the_form(
    client, db, monkeypatch
):
    monkeypatch.setattr(
        DATA,
        "content",
        DATA.content
        + [
            {
                "id": 4,
                "parent_id": 1,
                "type": "page",
                "title": "Filters",
                "body": "",
                "sort_order": 1,
            }
        ],
    )

    r = await post(
        client,
        "library/2/edit",
        {"title": "Filters", "body": "Half-typed new text"},
        ADMIN,
    )
    text = await r.text()

    assert r.url.path == "/turbine-tech-assist/library/2/edit"
    assert "A library page called Filters is already in this folder." in text
    assert "value='Filters'" in text and "Half-typed new text" in text
    assert db.updated == []


async def test_a_page_moves_to_the_homepage_as_one_edit(client, site, db):
    headers = await signed_in(client, ADMIN)
    page = await (
        await client.get("/turbine-tech-assist/library/2/move", headers=headers)
    ).text()

    r = await post(client, "library/2/move", {"parent": "0"}, ADMIN)

    assert "Now in: Gearbox" in page and "<option value='0'>Homepage</option>" in page
    assert ">Gearbox</option>" not in page
    assert r.url.path == "/turbine-tech-assist/library/oil-change"
    assert "Saved · Oil change" in await r.text()
    assert db.updated == [(2, "parent_id", None)]
    assert site.content[1]["edits"][-1]["changes"] == {"parent_id": [1, None]}


async def test_a_folder_cant_go_inside_itself(client, db):
    headers = await signed_in(client, ADMIN)
    page = await (
        await client.get("/turbine-tech-assist/library/1/move", headers=headers)
    ).text()

    r = await post(client, "library/1/move", {"parent": "1"}, ADMIN)

    assert "There's nowhere else to move it." in page
    assert "go inside itself" in await r.text()
    assert db.updated == []


async def test_a_move_is_refused_when_the_folder_has_that_title(client, db):
    DATA.content.append(
        {"id": 4, "parent_id": 1, "type": "page", "title": "Lost", "sort_order": 0}
    )

    r = await post(client, "library/3/move", {"parent": "1"}, ADMIN)

    assert "A library page called Lost is already in this folder." in await r.text()
    assert db.updated == []


async def test_two_adds_at_once_only_save_one(db):
    import asyncio

    from turbine_tech_assist.actions.content import add_item

    user = SimpleNamespace(id=ADMIN)
    first, second = await asyncio.gather(
        add_item(user, None, "folder", "Test"), add_item(user, None, "folder", "Test")
    )

    assert len(db.added) == 1
    assert sorted([first[1][:1], second[1][:1]]) == ["⚠", "✅"]


async def test_a_folder_called_other_always_comes_last(client, db):
    DATA.content += [
        {"id": 8, "parent_id": None, "type": "folder", "title": "Other"},
        {"id": 9, "parent_id": None, "type": "folder", "title": "Zebra"},
        {"id": 10, "parent_id": 1, "type": "folder", "title": "Other"},
        {"id": 11, "parent_id": 1, "type": "page", "title": "Zinc"},
    ]
    headers = await signed_in(client, ADMIN)

    async def page(path):
        return await (
            await client.get(f"/turbine-tech-assist/{path}", headers=headers)
        ).text()

    home, folder, where = (
        await page(""),
        await page("library/gearbox"),
        await page("library/new"),
    )

    assert home.index(">Zebra<") < home.index(">Other<")
    assert folder.index(">Zinc<") < folder.index(">Other<")
    assert where.index(">Zebra<") < where.index(">Other<")


async def test_the_library_address_opens_the_homepage_list(client, db):
    headers = await signed_in(client, ADMIN)

    r = await client.get(
        "/turbine-tech-assist/library", headers=headers, allow_redirects=False
    )
    slash = await client.get(
        "/turbine-tech-assist/library/", headers=headers, allow_redirects=False
    )

    assert r.status == 302
    assert r.headers["Location"] == "/turbine-tech-assist/#library"
    assert slash.headers["Location"] == "/turbine-tech-assist/library"
