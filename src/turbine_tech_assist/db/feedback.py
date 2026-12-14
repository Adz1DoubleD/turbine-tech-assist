"""Feedback conversations between people and the owner. Each row is one message;
a conversation is its first message (thread_id NULL) and every message whose
thread_id is that first message's id."""

from typing import Any

from ..store import DATA
from .core import db_session
from .notifications import ALERTS


async def feedback_counts() -> None:
    """Count the conversations waiting for the owner, and for each person the
    conversations with replies they haven't read."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT COUNT(DISTINCT COALESCE(thread_id, id)) AS n FROM feedback "
            "WHERE from_owner = 0 AND read_at IS NULL"
        )
        DATA.feedback_unread = int((await cur.fetchone() or {}).get("n") or 0)
        await cur.execute(
            "SELECT f.user_id, COUNT(DISTINCT COALESCE(f.thread_id, f.id)) AS n "
            "FROM feedback f JOIN users u ON u.user_id = f.user_id "
            "WHERE f.from_owner = 1 AND f.read_at IS NULL "
            "AND FIND_IN_SET('replies', COALESCE(u.alerts, %s)) GROUP BY f.user_id",
            (",".join(sorted(ALERTS)),),
        )
        DATA.unseen_replies = {
            int(r["user_id"]): int(r["n"]) for r in await cur.fetchall()
        }


async def feedback_add(
    user_id: int,
    message: str,
    thread_id: int | None = None,
    from_owner: bool = False,
    title: str | None = None,
) -> int:
    """Add a message to a conversation, or start one with its title. The other
    side's messages in it count as read. Returns the conversation's id."""
    async with db_session() as cur:
        await cur.execute(
            "INSERT INTO feedback (thread_id, title, user_id, from_owner, message) "
            "VALUES (%s, %s, %s, %s, %s)",
            (thread_id, title, user_id, int(from_owner), message),
        )
        thread = thread_id or int(cur.lastrowid)
        await cur.execute(
            "UPDATE feedback SET read_at = NOW() WHERE COALESCE(thread_id, id) = %s "
            "AND from_owner = %s AND read_at IS NULL",
            (thread, int(not from_owner)),
        )
    await feedback_counts()
    return thread


async def feedback_get(
    user_id: int | None = None, thread_id: int | None = None
) -> list[dict[str, Any]]:
    """Every message, or one person's, or one conversation's, in the order they
    were sent, with the conversation's title and the person's name and email."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT f.id, COALESCE(f.thread_id, f.id) AS thread, t.title, "
            "f.user_id, f.from_owner, f.message, f.sent_at, f.read_at, u.name, "
            "u.email FROM feedback f "
            "JOIN feedback t ON t.id = COALESCE(f.thread_id, f.id) "
            "LEFT JOIN users u ON u.user_id = f.user_id WHERE 1"
            + (" AND f.user_id = %s" if user_id is not None else "")
            + (" AND COALESCE(f.thread_id, f.id) = %s" if thread_id is not None else "")
            + " ORDER BY f.id",
            tuple(v for v in (user_id, thread_id) if v is not None),
        )
        return list(await cur.fetchall())


async def feedback_read(thread_id: int, by_owner: bool, user_id: int = 0) -> None:
    """Mark the other side's messages in a conversation read: the person's when
    the owner reads it, or the owner's when the person (user_id) does."""
    async with db_session() as cur:
        await cur.execute(
            "UPDATE feedback SET read_at = NOW() WHERE COALESCE(thread_id, id) = %s "
            "AND from_owner = %s AND read_at IS NULL"
            + ("" if by_owner else " AND user_id = %s"),
            (thread_id, int(not by_owner)) + (() if by_owner else (user_id,)),
        )
    await feedback_counts()
