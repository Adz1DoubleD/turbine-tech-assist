from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist.db as db
from turbine_tech_assist.actions import users as user_actions
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA

OWNER = 999
STRANGER = 123


@pytest.fixture(autouse=True)
def owner(monkeypatch):
    monkeypatch.setattr(SETTINGS, "owner_id", str(OWNER))


@pytest.fixture(autouse=True)
def no_db_requests(monkeypatch):
    saved = AsyncMock()
    monkeypatch.setattr(user_actions, "request_add", saved)
    monkeypatch.setattr(user_actions, "request_remove", AsyncMock())
    return saved


def startup_cursor(make_cursor, rows=None):
    cur = make_cursor()

    async def fetchall():
        return (rows or {}).get(cur.calls[-1][0], [])

    cur.fetchall = AsyncMock(side_effect=fetchall)
    return cur


@pytest.mark.asyncio
async def test_startup_finds_the_owner_before_counting_notifications(
    monkeypatch, make_cursor, patch_session
):
    monkeypatch.setattr(DATA, "io_boards", {})
    monkeypatch.setattr(SETTINGS, "owner_id", None)
    monkeypatch.setattr(SETTINGS, "owner_email", " Boss@Example.com ")
    cur = startup_cursor(
        make_cursor,
        {
            "SELECT user_id, name, email, is_admin FROM users": [
                {
                    "user_id": 5,
                    "name": "Sam",
                    "email": "sam@example.com",
                    "is_admin": 1,
                },
                {
                    "user_id": 7,
                    "name": "Boss",
                    "email": "boss@example.com",
                    "is_admin": 0,
                },
            ]
        },
    )
    patch_session(db, cur)
    await db.init_turbine_tech_assist_db()

    assert SETTINGS.owner_id == "7"
    ((_, params),) = [c for c in cur.calls if "JOIN notifications" in c[0]]
    assert params[0] == 7


@pytest.mark.asyncio
async def test_startup_loads_approved_users(monkeypatch, make_cursor, patch_session):
    monkeypatch.setattr(DATA, "io_boards", {})
    cur = startup_cursor(
        make_cursor,
        {
            "SELECT user_id FROM users WHERE is_approved = 1 OR is_admin = 1": [
                {"user_id": 5},
                {"user_id": 6},
            ]
        },
    )
    patch_session(db, cur)
    await db.init_turbine_tech_assist_db()

    sql = [c[0] for c in cur.calls]
    assert not any(s.startswith(("ALTER", "SHOW", "DROP")) for s in sql)
    assert DATA.approved == {5, 6}


@pytest.mark.asyncio
async def test_startup_loads_saved_requests(monkeypatch, make_cursor, patch_session):
    monkeypatch.setattr(DATA, "io_boards", {})
    cur = startup_cursor(
        make_cursor,
        {
            "SELECT user_id, request, name FROM users WHERE request IS NOT NULL": [
                {"user_id": 5, "request": "access", "name": "Five"},
                {"user_id": 6, "request": "admin", "name": None},
                {"user_id": 7, "request": "bogus", "name": "X"},
            ]
        },
    )
    patch_session(db, cur)
    await db.init_turbine_tech_assist_db()

    assert DATA.requests["access"] == {5: "Five"}
    assert DATA.requests["admin"] == {6: "6"}


@pytest.mark.asyncio
async def test_a_new_database_keeps_everyone_in_one_users_table(
    make_cursor, patch_session
):
    cur = make_cursor()
    patch_session(db, cur)

    await db.init_turbine_tech_assist_db()

    created = " ".join(c[0] for c in cur.calls if "EXISTS users" in c[0])
    assert "email VARCHAR(255) NOT NULL UNIQUE" in created
    assert "password_hash" in created and "request VARCHAR(10)" in created
    assert not any(
        "CREATE TABLE accounts" in c[0] or "CREATE TABLE requests" in c[0]
        for c in cur.calls
    )


@pytest.mark.asyncio
async def test_user_get(make_cursor, patch_session):
    cur = make_cursor(
        fetchone=[
            {"user_id": "7", "name": "x", "is_admin": 0, "is_approved": 1},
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

    assert cur.calls[0] == (
        "UPDATE users SET request = %s WHERE user_id = %s",
        ("access", 7),
    )
    assert cur.calls[1] == (
        "UPDATE users SET request = NULL WHERE user_id = %s AND request IS NOT NULL",
        (7,),
    )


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
