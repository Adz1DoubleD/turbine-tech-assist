"""People: their role, access and admin requests, and when they were last seen.
Their login is in the same table (see accounts.py)."""

import json
from typing import Any

from .core import db_session

USER_COLUMNS = "SELECT user_id, name, is_admin, last_login, is_approved FROM users"


async def admin_add(user_id: int, name: str | None = None) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET is_admin = 1 WHERE user_id = %s", (user_id,)
        )


async def admin_remove(user_id: int) -> bool:
    query = "UPDATE users SET is_admin = 0 WHERE user_id = %s"
    async with db_session() as cur:
        await cur.execute(query, (user_id,))
        return cur.rowcount > 0


async def user_add(user_id: int, name: str | None = None) -> bool:
    """Note someone has logged in. Returns True the first time."""
    async with db_session() as cur:
        await cur.execute("SELECT last_login FROM users WHERE user_id = %s", (user_id,))
        row = await cur.fetchone()
        await cur.execute(
            "UPDATE users SET last_login = NOW() WHERE user_id = %s", (user_id,)
        )
        return bool(row) and row["last_login"] is None


async def user_approve(user_id: int) -> bool:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET is_approved = 1 WHERE user_id = %s", (user_id,)
        )
        return cur.rowcount > 0


async def user_revoke(user_id: int) -> bool:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET is_approved = 0 WHERE user_id = %s", (user_id,)
        )
        return cur.rowcount > 0


async def request_add(user_id: int, kind: str, name: str | None = None) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET request = %s WHERE user_id = %s", (kind, user_id)
        )


async def request_remove(user_id: int) -> bool:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET request = NULL WHERE user_id = %s AND request IS NOT NULL",
            (user_id,),
        )
        return cur.rowcount > 0


async def users_get() -> list[dict[str, Any]]:
    async with db_session() as cur:
        await cur.execute(USER_COLUMNS)
        return [_user_from_row(r) for r in await cur.fetchall()]


async def user_get(user_id: int) -> dict[str, Any] | None:
    async with db_session() as cur:
        await cur.execute(f"{USER_COLUMNS} WHERE user_id = %s", (user_id,))
        row = await cur.fetchone()
        return _user_from_row(row) if row else None


def _user_from_row(record: Any) -> dict[str, Any]:
    return {
        "user_id": int(record["user_id"]),
        "name": record.get("name"),
        "is_admin": int(record["is_admin"]),
        "last_login": record.get("last_login"),
        "is_approved": int(record.get("is_approved") or 0),
    }


async def user_rename(user_id: int, name: str, old: str = "") -> None:
    """Change someone's name, and the "added by" and "edited by" of everything
    they've added or edited under their old name."""
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET name = %s WHERE user_id = %s", (name, user_id)
        )
        if not old or old == name:
            return
        for table in ("codes", "parts", "vessels"):
            await cur.execute(
                f"UPDATE {table} SET added_by = %s WHERE added_by = %s", (name, old)
            )
        for table in ("codes", "parts", "library"):
            await cur.execute(
                f"SELECT id, edits FROM {table} WHERE edits LIKE %s",
                (f"%{json.dumps(old)[1:-1]}%",),
            )
            for row in await cur.fetchall():
                edits = json.loads(row["edits"] or "[]")
                for edit in edits:
                    if edit.get("by") == old:
                        edit["by"] = name
                await cur.execute(
                    f"UPDATE {table} SET edits = %s WHERE id = %s",
                    (json.dumps(edits, ensure_ascii=False), row["id"]),
                )


async def user_seen(user_id: int) -> None:
    """Note that someone is using the site now."""
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET last_login = NOW() WHERE user_id = %s", (user_id,)
        )
