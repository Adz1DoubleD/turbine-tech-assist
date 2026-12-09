from types import SimpleNamespace

import pytest

import turbine_tech_assist.db as ts
from turbine_tech_assist.settings import SETTINGS

ROWS = [
    {"number": 3, "name": "Pump Retrofit"},
    {"number": 7, "name": "Pump Seals"},
]


def tables_db(make_cursor, task_lists=()):
    class Cursor(make_cursor):
        async def _fetchone(self):
            return (
                {"t": 1} if self.calls[-1][0].startswith("SHOW TABLES LIKE") else None
            )

        async def _fetchall(self):
            return list(task_lists) if "FROM task_lists" in self.calls[-1][0] else []

    return Cursor()


@pytest.mark.asyncio
async def test_start_loads_the_tasks(make_cursor, patch_session):
    patch_session(ts, tables_db(make_cursor, ROWS))

    await ts.init_turbine_tech_assist_db(SimpleNamespace(bot_data={}))

    assert SETTINGS.content.TASK_LISTS == {3: "Pump Retrofit", 7: "Pump Seals"}


@pytest.mark.asyncio
async def test_tasks_replace_swaps_the_whole_list(make_cursor, patch_session):
    cur = patch_session(ts, make_cursor())

    await ts.task_lists_replace(ROWS)

    sql = [c[0] for c in cur.calls]
    assert sql[:2] == ["START TRANSACTION", "DELETE FROM task_lists"]
    assert [c[1] for c in cur.calls if c[0].startswith("INSERT")] == [
        (3, "Pump Retrofit"),
        (7, "Pump Seals"),
    ]
    assert sql[-1] == "COMMIT"


@pytest.mark.asyncio
async def test_export_reads_the_table(make_cursor, patch_session):
    cur = patch_session(
        ts, make_cursor(fetchone=[{"t": "task_lists"}], fetchall=[ROWS])
    )

    assert await ts.db_tables("task_lists") == ROWS
    assert "SELECT number, name FROM task_lists ORDER BY number" in [
        c[0] for c in cur.calls
    ]
