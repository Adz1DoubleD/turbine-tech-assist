"""Logins: each person's email, name and password, in the users table."""

import json
from typing import Any

from .core import db_session
from .feedback import feedback_counts
from .notifications import notes_count


async def account_get(email: str | None = None, user_id: int | None = None) -> Any:
    async with db_session() as cur:
        await cur.execute(
            "SELECT user_id, email, name, password_hash, verified, failed_logins, "
            "locked_until > NOW() AS locked FROM users WHERE "
            + ("email = %s" if email is not None else "user_id = %s"),
            (email if email is not None else user_id,),
        )
        return await cur.fetchone()


async def account_add(
    email: str, name: str, password_hash: str, user_id: int | None = None
) -> int | None:
    async with db_session() as cur:
        if user_id is None:
            await cur.execute("SELECT COALESCE(MAX(user_id), 0) + 1 AS next FROM users")
            user_id = int((await cur.fetchone())["next"])
        await cur.execute(
            "INSERT IGNORE INTO users (user_id, email, name, password_hash) "
            "VALUES (%s, %s, %s, %s)",
            (user_id, email, name, password_hash),
        )
        return user_id if cur.rowcount else None


async def account_update(user_id: int, **fields: Any) -> None:
    allowed = {"password_hash", "verified", "failed_logins", "name", "invited_by"}
    sets = [f"{k} = %s" for k in fields if k in allowed]
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE users SET {', '.join(sets)} WHERE user_id = %s",
            (*(v for k, v in fields.items() if k in allowed), user_id),
        )


async def account_failed(user_id: int, limit: int = 5, minutes: int = 15) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET locked_until = IF(failed_logins + 1 >= %s, "
            "NOW() + INTERVAL %s MINUTE, locked_until), failed_logins = "
            "IF(failed_logins + 1 >= %s, 0, failed_logins + 1) WHERE user_id = %s",
            (limit, minutes, limit, user_id),
        )


async def alert_choices() -> dict[int, set[str]]:
    """The notifications each person has switched on: replies, requests,
    updates and the changes (added, edited, deleted). Anyone missing hasn't
    chosen, so gets the defaults (ALERTS)."""
    async with db_session() as cur:
        await cur.execute("SELECT user_id, alerts FROM users WHERE alerts IS NOT NULL")
        return {
            int(r["user_id"]): {k for k in r["alerts"].split(",") if k}
            for r in await cur.fetchall()
        }


async def push_save(user_id: int, phone: dict[str, Any]) -> None:
    """Remember a phone someone allowed notifications on, replacing any
    earlier copy of it, and keeping their five newest phones."""
    async with db_session() as cur:
        await cur.execute("SELECT push FROM users WHERE user_id = %s", (user_id,))
        row = await cur.fetchone() or {}
        phones = [
            p
            for p in json.loads(row.get("push") or "[]")
            if p.get("endpoint") != phone.get("endpoint")
        ] + [phone]
        await cur.execute(
            "UPDATE users SET push = %s WHERE user_id = %s",
            (json.dumps(phones[-5:]), user_id),
        )


async def push_drop(endpoint: str) -> None:
    """Forget a phone that no longer takes notifications."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT user_id, push FROM users WHERE push LIKE %s",
            (f"%{endpoint}%",),
        )
        for row in await cur.fetchall():
            phones = [
                p for p in json.loads(row["push"]) if p.get("endpoint") != endpoint
            ]
            await cur.execute(
                "UPDATE users SET push = %s WHERE user_id = %s",
                (json.dumps(phones) if phones else None, row["user_id"]),
            )


async def alert_choices_save(user_id: int, kinds: set[str]) -> None:
    """Save someone's switches and recount what's new for them."""
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET alerts = %s WHERE user_id = %s",
            (",".join(sorted(kinds)), user_id),
        )
    await notes_count()
    await feedback_counts()


async def account_emails() -> dict[int, str]:
    """Everyone's email, by user."""
    async with db_session() as cur:
        await cur.execute("SELECT user_id, email FROM users")
        return {int(r["user_id"]): r["email"] for r in await cur.fetchall()}


async def push_forget(user_id: int, devices: set[str]) -> None:
    """Stop notifications to devices that have been logged out."""
    if not devices:
        return
    async with db_session() as cur:
        await cur.execute("SELECT push FROM users WHERE user_id = %s", (user_id,))
        row = await cur.fetchone() or {}
        phones = [
            p
            for p in json.loads(row.get("push") or "[]")
            if p.get("device") not in devices
        ]
        await cur.execute(
            "UPDATE users SET push = %s WHERE user_id = %s",
            (json.dumps(phones) if phones else None, user_id),
        )
