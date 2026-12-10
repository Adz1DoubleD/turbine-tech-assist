import pytest

import turbine_tech_assist.db as ts
from turbine_tech_assist.helpers import find_wtg
from turbine_tech_assist.store import DATA

ROWS = [
    {"wtg": "WTB01", "serial": "1000101", "ip": "192.0.2.21"},
    {"wtg": "WTA01", "serial": "1000001", "ip": "192.0.2.11"},
    {"wtg": "WTA02", "serial": "SN-2", "ip": None},
]


def tables_db(make_cursor, wtgs=()):
    class Cursor(make_cursor):
        async def _fetchone(self):
            return (
                {"t": 1} if self.calls[-1][0].startswith("SHOW TABLES LIKE") else None
            )

        async def _fetchall(self):
            return list(wtgs) if "FROM wtgs" in self.calls[-1][0] else []

    return Cursor()


@pytest.mark.asyncio
async def test_start_loads_turbines_in_their_saved_order(make_cursor, patch_session):
    cur = patch_session(ts, tables_db(make_cursor, ROWS))

    await ts.init_turbine_tech_assist_db()

    assert list(DATA.turbines) == ["WTB01", "WTA01", "WTA02"]
    sql = [c[0] for c in cur.calls]
    assert (
        "SELECT wtg, serial, ip, latitude, longitude, aviation_light, "
        "navigation_light, fog_horn, wave_radar, bank_height FROM wtgs "
        "ORDER BY sort_order, wtg" in sql
    )
    assert find_wtg("A1") == (
        "WTA01",
        {
            "serial": "1000001",
            "ip": "192.0.2.11",
            "latitude": None,
            "longitude": None,
            "aviation_light": False,
            "navigation_light": False,
            "fog_horn": False,
            "wave_radar": False,
            "bank_height": None,
        },
    )
    assert find_wtg("C9") == ("WTC09", None)


@pytest.mark.asyncio
async def test_wtgs_replace_swaps_the_whole_list(make_cursor, patch_session):
    cur = patch_session(ts, make_cursor())

    await ts.wtgs_replace(
        [
            {
                "wtg": "WTA02",
                "serial": "2",
                "ip": "192.0.2.12",
                "latitude": 51.5,
                "longitude": -1.25,
                "aviation_light": True,
                "fog_horn": True,
                "bank_height": 1.2,
            },
            {"wtg": "WTA01", "serial": "1", "ip": None},
        ]
    )

    sql = [c[0] for c in cur.calls]
    assert sql[:2] == ["START TRANSACTION", "DELETE FROM wtgs"]
    assert [c[1] for c in cur.calls if c[0].startswith("INSERT")] == [
        ("WTA02", "2", "192.0.2.12", 51.5, -1.25, 1, 0, 1, 0, 1.2, 1),
        ("WTA01", "1", None, None, None, 0, 0, 0, 0, None, 2),
    ]
    assert sql[-1] == "COMMIT"


@pytest.mark.asyncio
async def test_export_reads_the_table(make_cursor, patch_session):
    rows = [{"name": "WTA01", "serial": "1", "ip": "192.0.2.11"}]
    cur = patch_session(ts, make_cursor(fetchone=[{"t": "wtgs"}], fetchall=[rows]))

    assert await ts.db_tables("wtgs") == rows
    assert (
        "SELECT wtg AS name, serial, ip, latitude, longitude, aviation_light, "
        "navigation_light, fog_horn, wave_radar, bank_height FROM wtgs ORDER BY sort_order, wtg"
    ) in [c[0] for c in cur.calls]
