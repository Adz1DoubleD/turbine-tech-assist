import pytest

import turbine_tech_assist.db as ts


@pytest.mark.asyncio
async def test_a_rename_only_changes_the_person(make_cursor, patch_session):
    cur = patch_session(ts, make_cursor())

    await ts.user_rename(4444, "Ann Lee")

    assert cur.calls == [
        ("UPDATE users SET name = %s WHERE user_id = %s", ("Ann Lee", 4444))
    ]
