from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist.db as ts

OWNER = 1
ADMIN = 5

NODES = [
    {
        "id": 1,
        "parent_id": None,
        "type": "folder",
        "title": "Torque",
        "body": None,
        "sort_order": 1,
    },
    {
        "id": 3,
        "parent_id": 1,
        "type": "page",
        "title": "Tower",
        "body": "t",
        "sort_order": 2,
    },
    {
        "id": 2,
        "parent_id": 1,
        "type": "page",
        "title": "Hub",
        "body": "h",
        "sort_order": 1,
    },
    {
        "id": 4,
        "parent_id": None,
        "type": "page",
        "title": "Safety",
        "body": "s",
        "sort_order": 2,
    },
]


@pytest.mark.asyncio
async def test_content_export_reads_the_rows_in_order(make_cursor, patch_session):
    cur = patch_session(
        ts,
        make_cursor(
            fetchone=[{"t": "content"}],
            fetchall=[
                sorted(NODES, key=lambda n: (n["sort_order"], n["id"])),
                [
                    {"node_id": 2, "path": "pdf/hub.pdf"},
                    {"node_id": 2, "path": "images/hub.jpg"},
                ],
            ],
        ),
    )

    rows = await ts.db_tables("content")

    assert [(r["path"], r["files"]) for r in rows] == [
        ("Torque", ""),
        ("Torque › Hub", "pdf/hub.pdf, images/hub.jpg"),
        ("Torque › Tower", ""),
        ("Safety", ""),
    ]
    assert rows[1] == {
        "id": 2,
        "path": "Torque › Hub",
        "type": "page",
        "title": "Hub",
        "body": "h",
        "files": "pdf/hub.pdf, images/hub.jpg",
        "parent_id": 1,
        "position": 1,
    }
    assert not any("FROM `content`" in c[0] for c in cur.calls)


def make(user_id):
    bot = SimpleNamespace(send_document=AsyncMock(), send_message=AsyncMock())
    query = SimpleNamespace(
        data="turbine:export:all",
        from_user=SimpleNamespace(id=user_id),
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
    )
    update = SimpleNamespace(
        callback_query=query, effective_chat=SimpleNamespace(id=user_id)
    )
    context = SimpleNamespace(
        bot=bot, bot_data={"is_turbine_tech_assist": True}, user_data={"is_admin": True}
    )
    return update, context


@pytest.mark.asyncio
async def test_everything_is_one_zip_with_a_csv_per_table_and_counts(monkeypatch):
    import io
    import zipfile

    from turbine_tech_assist.actions import transfers

    data = {
        "content": [{"id": 1, "path": "Safety"}],
        "io_boards": [{"board": "io1", "pin": "X1"}, {"board": "io1", "pin": "X2"}],
        "wtgs": [{"name": "WTA01", "serial": "1", "ip": "192.0.2.1"}],
        "task_lists": [{"number": 36, "name": "Blade Bolts"}],
        "codes": [],
        "parts": None,
    }

    async def db_tables(name):
        return data[name]

    monkeypatch.setattr(transfers, "db_tables", db_tables)

    archive, counts = await transfers.export_everything()

    names = zipfile.ZipFile(io.BytesIO(archive)).namelist()
    assert sorted(names) == [
        "content.csv",
        "io_boards.csv",
        "task_lists.csv",
        "turbines.csv",
    ]
    assert counts == [
        "Content: 1",
        "IO Boards: 2",
        "Turbines: 1",
        "Task Lists: 1",
        "Fault Codes: 0",
        "Spare Parts: 0",
    ]
