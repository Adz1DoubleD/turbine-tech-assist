import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist.db as ts
from turbine_tech_assist.store import DATA


@pytest.mark.asyncio
async def test_fault_code_add_success(make_cursor, patch_session):
    cur = make_cursor(fetchone=[{"id": 42}])
    patch_session(ts, cur)
    assert await ts.fault_code_add(code="E1", advice="check", parts="sensor") == 42
    assert cur.execute.call_args_list[0].args[1] == {
        "code": "E1",
        "advice": "check",
        "parts": "sensor",
        "added_by": None,
        "added_at": None,
        "edited_by": None,
        "edited_at": None,
        "changes": None,
        "status": "live",
    }


@pytest.mark.asyncio
async def test_fault_code_add_db_error_raises(make_cursor, patch_session):
    cur = make_cursor(error=RuntimeError("offline"))
    patch_session(ts, cur)
    with pytest.raises(RuntimeError, match="offline"):
        await ts.fault_code_add(code="E1")


@pytest.mark.asyncio
@pytest.mark.parametrize("rowcount,expected", [(1, True), (0, False)])
async def test_delete_entry_result(make_cursor, patch_session, rowcount, expected):
    cur = make_cursor(rowcount=rowcount)
    patch_session(ts, cur)
    assert await ts.delete_entry("codes", "code", "E1") is expected
    assert "DELETE FROM `codes` WHERE `code` = %s" in cur.execute.call_args.args[0]
    assert cur.execute.call_args.args[1] == ("E1",)


@pytest.mark.asyncio
async def test_delete_entry_db_error_raises(make_cursor, patch_session):
    cur = make_cursor(error=RuntimeError("offline"))
    patch_session(ts, cur)
    with pytest.raises(RuntimeError, match="offline"):
        await ts.delete_entry("parts", "id", 7)


@pytest.mark.asyncio
async def test_part_add_returns_new_id(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    cur.lastrowid = 42
    patch_session(ts, cur)
    assert await ts.part_add("PN123", "New pump") == 42
    assert cur.execute.call_args.args[1] == (
        "PN123",
        None,
        None,
        "New pump",
        None,
        "live",
    )


@pytest.mark.asyncio
async def test_part_add_duplicate_returns_none(make_cursor, patch_session):
    cur = make_cursor(rowcount=0)
    patch_session(ts, cur)
    assert await ts.part_add("PN123", "New pump") is None


@pytest.mark.asyncio
async def test_part_add_db_error_raises(make_cursor, patch_session):
    cur = make_cursor(error=RuntimeError("offline"))
    patch_session(ts, cur)
    with pytest.raises(RuntimeError, match="offline"):
        await ts.part_add("PN123", "New pump")


@pytest.mark.asyncio
async def test_admin_add_makes_someone_an_admin(make_cursor, patch_session):
    cur = make_cursor()
    patch_session(ts, cur)
    await ts.admin_add(123, "tester")
    assert cur.execute.call_args.args == (
        "UPDATE users SET is_admin = 1 WHERE user_id = %s",
        (123,),
    )


@pytest.mark.asyncio
async def test_admin_add_db_error_raises(make_cursor, patch_session):
    cur = make_cursor(error=RuntimeError("offline"))
    patch_session(ts, cur)
    with pytest.raises(RuntimeError, match="offline"):
        await ts.admin_add(123)


@pytest.mark.asyncio
@pytest.mark.parametrize("rowcount,expected", [(1, True), (0, False)])
async def test_admin_remove_result(make_cursor, patch_session, rowcount, expected):
    cur = make_cursor(rowcount=rowcount)
    patch_session(ts, cur)
    assert await ts.admin_remove(123) is expected


@pytest.mark.asyncio
async def test_admin_remove_db_error_raises(make_cursor, patch_session):
    cur = make_cursor(error=RuntimeError("offline"))
    patch_session(ts, cur)
    with pytest.raises(RuntimeError, match="offline"):
        await ts.admin_remove(123)


@pytest.mark.asyncio
async def test_a_first_login_returns_true(make_cursor, patch_session):
    cur = make_cursor(fetchone=[{"last_login": None}])
    patch_session(ts, cur)
    assert await ts.user_add(123, "bob") is True
    assert cur.execute.call_args_list[1].args == (
        "UPDATE users SET last_login = NOW() WHERE user_id = %s",
        (123,),
    )


@pytest.mark.asyncio
async def test_user_add_existing_user_updates_and_returns_false(
    make_cursor, patch_session
):
    cur = make_cursor(fetchone=[{"last_login": "2026-12-01"}])
    patch_session(ts, cur)
    assert await ts.user_add(123, "bob") is False


@pytest.mark.asyncio
async def test_users_get_maps_and_casts(make_cursor, patch_session):
    cur = make_cursor(
        fetchall=[
            [
                {
                    "user_id": "123",
                    "name": "bob",
                    "is_admin": "1",
                    "last_login": "T",
                    "invited_by": 456,
                    "created_at": "J",
                },
                {"user_id": 456, "name": None, "is_admin": 0, "last_login": None},
            ]
        ]
    )
    patch_session(ts, cur)
    assert await ts.users_get() == [
        {
            "user_id": 123,
            "name": "bob",
            "is_admin": 1,
            "last_login": "T",
            "is_approved": 0,
            "invited_by": 456,
            "created_at": "J",
        },
        {
            "user_id": 456,
            "name": None,
            "is_admin": 0,
            "last_login": None,
            "is_approved": 0,
            "invited_by": None,
            "created_at": None,
        },
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["part_no", "stock_no", "location", "description"])
async def test_part_update_success(make_cursor, patch_session, field):
    cur = make_cursor(rowcount=1)
    patch_session(ts, cur)
    assert await ts.part_update(7, {field: "new value"}) is True
    assert (
        f"UPDATE parts SET `{field}` = %s WHERE id = %s"
        in cur.execute.call_args.args[0]
    )
    assert cur.execute.call_args.args[1] == ("new value", 7)


@pytest.mark.asyncio
async def test_part_update_rejects_unknown_field(make_cursor, patch_session):
    cur = make_cursor()
    patch_session(ts, cur)
    with pytest.raises(ValueError):
        await ts.part_update(7, {"id = 1; DROP TABLE parts; --": "x"})
    cur.execute.assert_not_called()


@pytest.mark.asyncio
async def test_part_update_db_error_raises(make_cursor, patch_session):
    cur = make_cursor(error=RuntimeError("offline"))
    patch_session(ts, cur)
    with pytest.raises(RuntimeError, match="offline"):
        await ts.part_update(7, {"description": "x"})


@pytest.mark.asyncio
async def test_fault_code_add_passes_times_and_editor(make_cursor, patch_session):
    cur = make_cursor(fetchone=[{"id": 42}])
    patch_session(ts, cur)
    added_at = datetime(2026, 7, 2, 0, 30)

    await ts.fault_code_add(
        code="E1",
        added_by="@alice",
        added_at=added_at,
        edited_by="@bob",
        edited_at="2026-07-02 00:30",
    )

    sql, params = cur.execute.call_args_list[0].args
    assert "COALESCE(%(added_at)s, NOW())" in sql
    assert "COALESCE(%(edited_at)s" in sql
    assert params["added_at"] == added_at
    assert params["edited_by"] == "@bob"
    assert params["edited_at"] == "2026-07-02 00:30"


@pytest.mark.asyncio
async def test_fault_code_add_editor_defaults_to_adder(make_cursor, patch_session):
    cur = make_cursor(fetchone=[{"id": 42}])
    patch_session(ts, cur)

    await ts.fault_code_add(code="E1", added_by="@alice")

    assert cur.execute.call_args_list[0].args[1]["edited_by"] == "@alice"


@pytest.mark.asyncio
async def test_part_add_saves_who_added_it(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    cur.lastrowid = 42
    patch_session(ts, cur)

    assert await ts.part_add("PN123", "New pump", added_by="@alice") == 42
    sql, params = cur.execute.call_args.args
    assert "added_by" in sql
    assert params == ("PN123", None, None, "New pump", "@alice", "live")


@pytest.mark.asyncio
async def test_part_add_saves_the_stock_number(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    cur.lastrowid = 42
    patch_session(ts, cur)

    await ts.part_add("PN123", "New pump", stock_no="10255168")

    sql, params = cur.execute.call_args.args
    assert "stock_no" in sql
    assert params[1] == "10255168"


@pytest.mark.asyncio
async def test_part_update_can_change_the_stock_number(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    patch_session(ts, cur)

    assert await ts.part_update(7, {"stock_no": "10255168"})
    assert "`stock_no`" in cur.execute.call_args.args[0]


@pytest.mark.asyncio
async def test_part_update_with_editor_appends_history(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    patch_session(ts, cur)

    assert (
        await ts.part_update(
            7,
            {"description": "new", "location": "B1"},
            "@bob",
            "2026-07-02 00:30",
            old={"description": "old"},
        )
        is True
    )
    sql, params = cur.execute.call_args.args
    assert "`description` = %s" in sql
    assert "JSON_ARRAY_APPEND" in sql
    assert "`location` = %s" in sql
    assert params[0:4] == ("new", "B1", "@bob", "2026-07-02 00:30")
    assert json.loads(params[4]) == {
        "description": ["old", "new"],
        "location": [None, "B1"],
    }
    assert params[5] == 7
    assert "CAST(%s AS JSON)" in sql


@pytest.mark.asyncio
async def test_database_url_is_read_when_connecting(monkeypatch):
    calls = []

    async def create_pool(**kwargs):
        calls.append(kwargs)
        return object()

    monkeypatch.setattr(ts.core.aiomysql, "create_pool", create_pool)
    monkeypatch.setenv("JAWSDB_URL", "mysql://u:p@main-host:3306/maindb")
    monkeypatch.setattr(ts.core.SETTINGS, "db_url", "mysql://u:p@ts-host:3306/tsdb")
    monkeypatch.setattr(ts.core, "_pool", None)

    await ts.get_db_pool()

    assert [(c["host"], c["db"]) for c in calls] == [("ts-host", "tsdb")]


@pytest.mark.asyncio
async def test_host_database_is_never_used_as_a_fallback(monkeypatch):
    create_pool = AsyncMock()
    monkeypatch.setattr(ts.core.aiomysql, "create_pool", create_pool)
    monkeypatch.setenv("JAWSDB_URL", "mysql://u:p@main-host:3306/maindb")
    monkeypatch.setattr(ts.core.SETTINGS, "db_url", None)
    monkeypatch.setattr(ts.core.SETTINGS, "env_prefix", "TURBINE_TECH_ASSIST_")
    monkeypatch.setattr(ts.core, "_pool", None)

    with pytest.raises(RuntimeError, match="TURBINE_TECH_ASSIST_DB_URL is not set"):
        await ts.get_db_pool()

    create_pool.assert_not_awaited()


@pytest.mark.asyncio
async def test_export_only_reads_turbine_tech_assist_tables(make_cursor, patch_session):
    cur = make_cursor()
    patch_session(ts, cur)

    assert await ts.db_tables("pairs") is None
    cur.execute.assert_not_called()


@pytest.mark.asyncio
async def test_new_database_starts_empty_without_an_error(
    make_cursor, patch_session, caplog
):
    cur = make_cursor()
    patch_session(ts, cur)
    await ts.init_turbine_tech_assist_db()

    sql = [" ".join(c[0].split()) for c in cur.calls]
    created = [s.split()[5] for s in sql if s.startswith("CREATE TABLE")]
    assert created == [
        "codes",
        "users",
        "parts",
        "library",
        "attachments",
        "wtgs",
        "task_lists",
        "vessels",
        "site_settings",
        "feedback",
        "stats",
        "notifications",
    ]
    assert all(s.startswith("CREATE TABLE IF NOT EXISTS") for s in sql if "TABLE" in s)
    assert not any(s.startswith(("SHOW", "ALTER", "RENAME", "DROP")) for s in sql)
    assert DATA.content == [] and DATA.attachments == [] and DATA.content_loaded
    assert DATA.turbines == {}
    assert not [r for r in caplog.records if r.levelname in ("WARNING", "ERROR")]


@pytest.mark.asyncio
async def test_a_part_that_fails_to_load_reaches_sentry_and_the_rest_loads(
    monkeypatch, make_cursor, patch_session, caplog
):
    cur = make_cursor()
    plain = cur._execute

    async def execute(*args):
        if "FROM library" in args[0]:
            raise RuntimeError("library table is broken")
        await plain(*args)

    async def fetchall():
        return [{"wtg": "WT01"}] if "FROM wtgs" in cur.calls[-1][0] else []

    cur.execute.side_effect = execute
    cur.fetchall.side_effect = fetchall
    monkeypatch.setattr(DATA, "content_loaded", False)
    patch_session(ts, cur)

    await ts.init_turbine_tech_assist_db()

    (failed,) = [r for r in caplog.records if r.levelname == "ERROR"]
    assert failed.getMessage() == "Turbine Tech Assist content failed to load"
    assert failed.exc_info[1].args == ("library table is broken",)
    assert not DATA.content_loaded and "WT01" in DATA.turbines


@pytest.mark.asyncio
async def test_tables_are_only_made_when_missing(make_cursor, patch_session):
    cur = patch_session(ts, make_cursor())

    await ts.init_turbine_tech_assist_db()

    made = [c[0] for c in cur.calls if "CREATE TABLE" in c[0]]
    assert made and all(c.startswith("CREATE TABLE IF NOT EXISTS") for c in made)


@pytest.mark.asyncio
async def test_a_waiting_part_is_saved_as_waiting(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    patch_session(ts, cur)

    await ts.part_add("PN123", "New pump", added_by=5, status="waiting")

    assert cur.execute.call_args.args[1][-1] == "waiting"


@pytest.mark.asyncio
async def test_a_pending_change_is_kept_and_cleared(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    patch_session(ts, cur)

    await ts.pending_set("code", 5, {"by": 1, "kind": "remove", "reason": "Old"})
    await ts.pending_set("task_list", 7, None)

    (keep, kept), (clear, cleared) = (c.args for c in cur.execute.call_args_list)
    assert keep == "UPDATE codes SET pending = %s WHERE id = %s"
    assert json.loads(kept[0]) == {"by": 1, "kind": "remove", "reason": "Old"}
    assert clear == "UPDATE task_lists SET pending = %s WHERE number = %s"
    assert cleared == (None, 7)


@pytest.mark.asyncio
async def test_a_declined_submission_deletes_only_waiting_rows(
    make_cursor, patch_session
):
    cur = make_cursor(rowcount=1)
    patch_session(ts, cur)

    await ts.waiting_delete("library", [9, 8])

    assert [c.args for c in cur.execute.call_args_list] == [
        ("DELETE FROM library WHERE id = %s AND status = 'waiting'", (9,)),
        ("DELETE FROM library WHERE id = %s AND status = 'waiting'", (8,)),
    ]


async def test_a_database_error_is_left_for_the_caller_to_report(monkeypatch):
    from contextlib import asynccontextmanager

    import sentry_sdk

    from turbine_tech_assist.db import core

    @asynccontextmanager
    async def opened(*_):
        yield SimpleNamespace(cursor=opened)

    async def pool():
        return SimpleNamespace(acquire=opened)

    reported = []
    monkeypatch.setattr(core, "get_db_pool", pool)
    monkeypatch.setattr(sentry_sdk, "capture_exception", reported.append)

    with pytest.raises(RuntimeError, match="offline"):
        async with core.db_session():
            raise RuntimeError("offline")

    assert reported == []


async def test_turning_a_phone_off_only_touches_your_own_phones(
    make_cursor, patch_session
):
    phones = [{"endpoint": "https://push.example.com/a"}, {"endpoint": "%"}]
    cur = make_cursor(fetchall=[[{"user_id": 5, "push": json.dumps(phones)}]])
    patch_session(ts, cur)

    await ts.push_drop("https://push.example.com/a", 5)

    select, update = (c.args for c in cur.execute.call_args_list)
    assert "user_id = %s AND LOCATE(%s, push)" in select[0]
    assert select[1] == (5, "https://push.example.com/a")
    assert update[1] == (json.dumps([{"endpoint": "%"}]), 5)


async def test_a_wildcard_address_changes_nobody(make_cursor, patch_session):
    phones = [{"endpoint": "https://push.example.com/a"}]
    cur = make_cursor(fetchall=[[{"user_id": 5, "push": json.dumps(phones)}]])
    patch_session(ts, cur)

    await ts.push_drop("%", 5)
    await ts.push_drop("", 5)

    assert len(cur.execute.call_args_list) == 1
    assert "LIKE" not in cur.execute.call_args_list[0].args[0]


@pytest.mark.asyncio
async def test_start_up_only_reads_columns_the_tables_have(make_cursor, patch_session):
    import re

    from turbine_tech_assist.db.schema import TABLES

    cur = patch_session(ts, make_cursor())
    await ts.init_turbine_tech_assist_db()

    columns = {
        m.group(1): set(re.findall(r"^\s+([a-z_]+) [A-Z]", m.group(2), re.M))
        for m in (
            re.search(r"CREATE TABLE IF NOT EXISTS (\w+) \((.*)\)", t, re.S)
            for t in TABLES
        )
        if m
    }
    for sql in (" ".join(c[0].split()) for c in cur.calls):
        found = re.match(r"SELECT (.+?) FROM (\w+)(.*)", sql)
        if not found or found.group(2) not in columns or " JOIN " in sql:
            continue
        named = re.findall(r"[a-z_]+", found.group(1))
        order = re.search(r"ORDER BY (.+)", found.group(3))
        named += re.findall(r"[a-z_]+", order.group(1)) if order else []
        assert set(named) - {"as", "n"} <= columns[found.group(2)], sql
