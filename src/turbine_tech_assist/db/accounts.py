"""Website accounts: email, name and password for logging in without Telegram."""

from typing import Any

from .core import db_session

WEB_IDS = 10**15


async def account_get(email: str | None = None, user_id: int | None = None) -> Any:
    async with db_session() as cur:
        await cur.execute(
            "SELECT user_id, email, name, password_hash, verified, failed_logins, "
            "locked_until > NOW() AS locked FROM accounts WHERE "
            + ("email = %s" if email is not None else "user_id = %s"),
            (email if email is not None else user_id,),
        )
        return await cur.fetchone()


async def account_add(
    email: str, name: str, password_hash: str, user_id: int | None = None
) -> int | None:
    async with db_session() as cur:
        if user_id is None:
            await cur.execute(
                "SELECT GREATEST(COALESCE(MAX(user_id), %s), %s) + 1 AS next "
                "FROM accounts WHERE user_id > %s",
                (WEB_IDS, WEB_IDS, WEB_IDS),
            )
            user_id = int((await cur.fetchone())["next"])
        await cur.execute(
            "INSERT IGNORE INTO accounts (user_id, email, name, password_hash) "
            "VALUES (%s, %s, %s, %s)",
            (user_id, email, name, password_hash),
        )
        return user_id if cur.rowcount else None


async def account_update(user_id: int, **fields: Any) -> None:
    allowed = {"password_hash", "verified", "failed_logins", "name"}
    sets = [f"{k} = %s" for k in fields if k in allowed]
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE accounts SET {', '.join(sets)} WHERE user_id = %s",
            (*(v for k, v in fields.items() if k in allowed), user_id),
        )


async def account_failed(user_id: int, limit: int = 5, minutes: int = 15) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE accounts SET locked_until = IF(failed_logins + 1 >= %s, "
            "NOW() + INTERVAL %s MINUTE, locked_until), failed_logins = "
            "IF(failed_logins + 1 >= %s, 0, failed_logins + 1) WHERE user_id = %s",
            (limit, minutes, limit, user_id),
        )


async def email_muted() -> dict[int, set[str]]:
    async with db_session() as cur:
        await cur.execute("SELECT user_id, kind FROM email_muted")
        muted: dict[int, set[str]] = {}
        for r in await cur.fetchall():
            muted.setdefault(int(r["user_id"]), set()).add(r["kind"])
        return muted


async def email_mute_toggle(user_id: int, kind: str) -> bool:
    async with db_session() as cur:
        await cur.execute(
            "DELETE FROM email_muted WHERE user_id = %s AND kind = %s", (user_id, kind)
        )
        if cur.rowcount:
            return True
        await cur.execute(
            "INSERT INTO email_muted (user_id, kind) VALUES (%s, %s)", (user_id, kind)
        )
        return False
