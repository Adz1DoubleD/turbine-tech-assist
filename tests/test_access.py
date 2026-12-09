from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist
import turbine_tech_assist.db as db
from turbine_tech_assist.actions import users as user_actions
from turbine_tech_assist.settings import SETTINGS

OWNER = 999
STRANGER = 123


@pytest.fixture(autouse=True)
def owner(monkeypatch):
    monkeypatch.setattr(SETTINGS, "owner_id", str(OWNER))


@pytest.fixture(autouse=True)
def no_db_requests(monkeypatch):
    saved = AsyncMock()
    monkeypatch.setattr(user_actions, "request_add", saved)
    monkeypatch.setattr(turbine_tech_assist, "application", SimpleNamespace(bot=None))
    monkeypatch.setattr(user_actions, "request_remove", AsyncMock())
    return saved


def make_context(approved=()):
    context = SimpleNamespace(
        user_data={},
        bot_data={
            "is_turbine_tech_assist": True,
            "turbine_tech_assist_admins": {},
            "turbine_tech_assist_approved": set(approved),
        },
        bot=SimpleNamespace(send_message=AsyncMock()),
    )
    if turbine_tech_assist.application is not None:
        turbine_tech_assist.application.bot = context.bot
    return context


def make_query(data, user_id=STRANGER):
    query = SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=user_id, username="someone", full_name="Some One"),
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
    )
    return SimpleNamespace(callback_query=query), query


def callbacks(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


@pytest.mark.asyncio
async def test_startup_loads_approved_users(monkeypatch, make_cursor, patch_session):
    monkeypatch.setattr(SETTINGS.content, "IO_BOARDS", {})
    cur = make_cursor(
        fetchone=[{"t": "codes"}, {"t": "users"}, {"t": "parts"}, {"t": "stock_no"}],
        fetchall=[[], [], [{"user_id": 5}, {"user_id": 6}], []],
    )
    patch_session(db, cur)
    app = SimpleNamespace(bot_data={})

    await db.init_turbine_tech_assist_db(app)

    sql = [c.args[0] for c in cur.execute.call_args_list]
    assert "SELECT user_id FROM users WHERE is_approved = 1 OR is_admin = 1" in sql
    assert not any("ALTER TABLE" in s for s in sql)
    assert app.bot_data["turbine_tech_assist_approved"] == {5, 6}


@pytest.mark.asyncio
async def test_startup_loads_saved_requests(monkeypatch, make_cursor, patch_session):
    monkeypatch.setattr(SETTINGS.content, "IO_BOARDS", {})
    cur = make_cursor()

    async def fetchone():
        sql = cur.calls[-1][0]
        return {"t": sql.split("'")[1]} if sql.startswith("SHOW TABLES") else None

    async def fetchall():
        if cur.calls[-1][0] == "SELECT user_id, kind, name FROM requests":
            return [
                {"user_id": 5, "kind": "access", "name": "@five"},
                {"user_id": 6, "kind": "admin", "name": None},
                {"user_id": 7, "kind": "bogus", "name": "@x"},
            ]
        return []

    cur.fetchone = AsyncMock(side_effect=fetchone)
    cur.fetchall = AsyncMock(side_effect=fetchall)
    patch_session(db, cur)
    app = SimpleNamespace(bot_data={})

    await db.init_turbine_tech_assist_db(app)

    assert app.bot_data["pending_access_requests"] == {5: "@five"}
    assert app.bot_data["pending_admin_requests"] == {6: "6"}
    assert not any("CREATE TABLE requests" in c[0] for c in cur.calls)


@pytest.mark.asyncio
async def test_requests_table_created_when_missing(make_cursor, patch_session):
    cur = make_cursor()
    patch_session(db, cur)

    await db.init_turbine_tech_assist_db(SimpleNamespace(bot_data={}))

    assert any("CREATE TABLE requests" in c[0] for c in cur.calls)


@pytest.mark.asyncio
async def test_user_get(make_cursor, patch_session):
    cur = make_cursor(
        fetchone=[
            {"user_id": "7", "username": "x", "is_admin": 0, "is_approved": 1},
            None,
        ]
    )
    patch_session(db, cur)

    found = await db.user_get(7)
    missing = await db.user_get(8)

    assert found["user_id"] == 7 and found["is_approved"] == 1
    assert missing is None
    assert cur.calls[0][0].endswith("FROM users WHERE user_id = %s")


@pytest.mark.asyncio
async def test_request_add_and_remove(make_cursor, patch_session):
    cur = make_cursor(rowcount=1)
    patch_session(db, cur)

    await db.request_add(7, "access", "@x")
    assert await db.request_remove(7) is True

    assert cur.calls[0][1] == (7, "access", "@x")
    assert cur.calls[1] == ("DELETE FROM requests WHERE user_id = %s", (7,))


@pytest.mark.parametrize("rowcount, expected", [(1, True), (0, False)])
@pytest.mark.asyncio
async def test_user_revoke(make_cursor, patch_session, rowcount, expected):
    import turbine_tech_assist.db as ts

    cur = make_cursor(rowcount=rowcount)
    patch_session(ts, cur)

    assert await ts.user_revoke(7) is expected
    assert cur.execute.call_args.args == (
        "UPDATE users SET is_approved = 0 WHERE user_id = %s",
        (7,),
    )
