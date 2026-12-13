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
            fetchone=[{"t": "library"}],
            fetchall=[
                sorted(NODES, key=lambda n: (n["sort_order"], n["id"])),
                [
                    {"node_id": 2, "path": "pdf/hub.pdf"},
                    {"node_id": 2, "path": "images/hub.jpg"},
                ],
            ],
        ),
    )

    rows = await ts.db_tables("library")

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


@pytest.mark.asyncio
async def test_everything_is_one_zip_with_a_csv_per_table_and_counts(monkeypatch):
    import io
    import zipfile

    from turbine_tech_assist.actions import transfers

    data = {
        "library": [{"id": 1, "path": "Safety"}],
        "wtgs": [{"name": "WTA01", "serial": "1", "ip": "192.0.2.1"}],
        "task_lists": [{"number": 36, "name": "Blade Bolts"}],
        "vessels": [{"name": "Boat One", "draft": 1.8}],
        "viewers": [{"name": "Turbine", "link": "https://example.com/v"}],
        "codes": [],
        "parts": None,
    }

    async def db_tables(name):
        return data[name]

    monkeypatch.setattr(transfers, "db_tables", db_tables)

    archive, counts = await transfers.export_everything()

    names = zipfile.ZipFile(io.BytesIO(archive)).namelist()
    assert sorted(names) == [
        "interactive_viewers.csv",
        "library.csv",
        "task_lists.csv",
        "turbines.csv",
        "vessels.csv",
    ]
    assert counts == [
        "Library: 1",
        "Turbines: 1",
        "Task Lists: 1",
        "Vessels: 1",
        "Interactive Viewers: 1",
        "Fault Codes: 0",
        "Spare Parts: 0",
    ]


@pytest.mark.asyncio
async def test_the_viewers_export_reads_the_saved_setting(make_cursor, patch_session):
    patch_session(
        ts,
        make_cursor(fetchone=[{"value": '[{"name": "Turbine", "link": "https://x"}]'}]),
    )

    assert await ts.db_tables("viewers") == [{"name": "Turbine", "link": "https://x"}]


@pytest.mark.asyncio
async def test_the_users_export_never_has_passwords(make_cursor, patch_session):
    cur = patch_session(ts, make_cursor(fetchall=[[{"user_id": 1, "name": "Ann"}]]))

    rows = await ts.db_tables("users")

    assert rows == [{"user_id": 1, "name": "Ann"}]
    sql = cur.calls[-1][0]
    assert sql.startswith("SELECT user_id, name, email")
    assert "password" not in sql and "locked" not in sql and "*" not in sql
