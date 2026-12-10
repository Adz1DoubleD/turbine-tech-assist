import json

import pytest

import turbine_tech_assist.db as ts


@pytest.mark.asyncio
async def test_a_rename_follows_into_added_by_and_edits(make_cursor, patch_session):
    edits = [{"by": "ann", "at": "x"}, {"by": "boss", "at": "y"}]
    cur = patch_session(
        ts, make_cursor(fetchall=[[{"id": 5, "edits": json.dumps(edits)}], [], []])
    )

    await ts.user_rename(4444, "Ann Lee", "ann")

    sql = [c for c in cur.calls]
    assert (
        "UPDATE users SET name = %s WHERE user_id = %s",
        ("Ann Lee", 4444),
    ) in sql
    for table in ("codes", "parts", "vessels"):
        assert (
            f"UPDATE {table} SET added_by = %s WHERE added_by = %s",
            ("Ann Lee", "ann"),
        ) in sql
    (saved,) = [c for c in sql if c[0] == "UPDATE codes SET edits = %s WHERE id = %s"]
    assert [e["by"] for e in json.loads(saved[1][0])] == ["Ann Lee", "boss"]


@pytest.mark.asyncio
async def test_a_rename_without_an_old_name_only_renames_the_person(
    make_cursor, patch_session
):
    cur = patch_session(ts, make_cursor())

    await ts.user_rename(4444, "Ann Lee")

    assert cur.calls == [
        ("UPDATE users SET name = %s WHERE user_id = %s", ("Ann Lee", 4444))
    ]
