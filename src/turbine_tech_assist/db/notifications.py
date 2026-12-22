"""Notifications on the website, one row each, always for one person (user_id):
news about their account, a submission waiting for an admin (waiting, one row
per admin, its ref in undo_ref so all of them clear once it's decided; these
only go to phones, as the Admin page lists the submissions themselves), or what
happened to their own submission (decision). Each person has a mark, the
newest notification they've cleared (notes_seen), plus the ones above it
they've cleared one at a time (notes_hidden). Requests and feedback
aren't kept here; they show from their own tables while they wait."""

from typing import Any

from ..settings import SETTINGS
from ..store import DATA
from .core import db_session

FOR_THEM = "n.user_id = u.user_id"
NEW = (
    "n.id > COALESCE(u.notes_seen, 0) AND n.kind <> 'waiting' "
    "AND NOT FIND_IN_SET(n.id, COALESCE(u.notes_hidden, ''))"
)


async def notes_count() -> None:
    """Count each person's new notifications for their Profile badge, and the
    owner's new joined ones, which are on the Admin page, for its badge."""
    owner = int(SETTINGS.owner_id or 0)
    async with db_session() as cur:
        await cur.execute(
            "SELECT u.user_id, SUM(n.kind <> 'joined') AS n, "
            "SUM(n.kind = 'joined') AS joined FROM users u JOIN notifications n "
            f"ON {NEW} AND {FOR_THEM} "
            "WHERE u.is_approved = 1 OR u.is_admin = 1 OR u.user_id = %s "
            "GROUP BY u.user_id",
            (owner,),
        )
        rows = await cur.fetchall()
        DATA.unread_notes = {int(r["user_id"]): int(r["n"]) for r in rows if r["n"]}
        DATA.people_unread = sum(
            int(r["joined"]) for r in rows if int(r["user_id"]) == owner
        )


async def notes_add(
    kind: str,
    text: str,
    path: str = "",
    undo_ref: str | None = None,
    user_id: int | None = None,
    by_id: int | None = None,
) -> int:
    """Add a notification. The first line of text is its title; path is the
    page it opens, under home; undo_ref is the submission it's about. Returns
    its id."""
    async with db_session() as cur:
        await cur.execute(
            "INSERT INTO notifications (kind, user_id, by_id, text, path, undo_ref) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (kind, user_id, by_id, text, path, undo_ref),
        )
        note_id = int(cur.lastrowid or 0)
    await notes_count()
    return note_id


async def notes_drop(ref: str) -> None:
    """Take away every admin's notification about a submission once it's been
    decided or withdrawn."""
    async with db_session() as cur:
        await cur.execute(
            "DELETE FROM notifications WHERE kind = 'waiting' AND undo_ref = %s",
            (ref,),
        )
    await notes_count()


async def push_targets(note_id: int) -> list[dict[str, Any]]:
    """The person a notification is for, with their phones (push) and the
    notification's text and path, if they have a phone set up and still have
    access."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT u.user_id, u.push, n.text, n.path FROM notifications n "
            f"JOIN users u ON n.id = %s AND {FOR_THEM} "
            "WHERE u.push IS NOT NULL "
            "AND (u.is_approved = 1 OR u.is_admin = 1 OR u.user_id = %s)",
            (note_id, int(SETTINGS.owner_id or 0)),
        )
        return list(await cur.fetchall())


async def push_people(user_ids: list[int]) -> list[dict[str, Any]]:
    """Which of these people have a device set up for notifications."""
    if not user_ids:
        return []
    async with db_session() as cur:
        await cur.execute(
            "SELECT user_id, push FROM users WHERE push IS NOT NULL AND user_id IN ("
            + ",".join(["%s"] * len(user_ids))
            + ")",
            user_ids,
        )
        return list(await cur.fetchall())


async def notes_get(user_id: int, limit: int = 50) -> list[dict[str, Any]]:
    """One person's notifications they haven't cleared, newest first, with who
    each is from."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT n.id, n.kind, n.text, n.path, n.undo_ref, n.sent_at, "
            "b.name AS by_name FROM users u "
            f"JOIN notifications n ON {NEW} AND {FOR_THEM} "
            "LEFT JOIN users b ON b.user_id = n.by_id "
            "WHERE u.user_id = %s ORDER BY n.id DESC LIMIT %s",
            (user_id, limit),
        )
        return list(await cur.fetchall())


async def notes_read(user_id: int, newest: int) -> None:
    """Clear a person's notifications up to the newest one they were shown."""
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET notes_seen = GREATEST(COALESCE(notes_seen, 0), %s) "
            "WHERE user_id = %s",
            (newest, user_id),
        )
        await cur.execute(
            "UPDATE users u SET u.notes_hidden = (SELECT GROUP_CONCAT(n.id) "
            "FROM notifications n WHERE FIND_IN_SET(n.id, u.notes_hidden) AND "
            "n.id > COALESCE(u.notes_seen, 0)) "
            "WHERE u.user_id = %s AND u.notes_hidden IS NOT NULL",
            (user_id,),
        )
    await notes_count()


async def decisions_get(user_id: int, limit: int = 30) -> list[dict[str, Any]]:
    """What happened to one person's submissions lately, newest first, cleared
    from their notifications or not."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT text, sent_at FROM notifications WHERE kind = 'decision' "
            "AND user_id = %s ORDER BY id DESC LIMIT %s",
            (user_id, limit),
        )
        return list(await cur.fetchall())


async def notes_hide(user_id: int, note_id: int) -> None:
    """Clear one of a person's notifications on its own."""
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET notes_hidden = CONCAT_WS(',', NULLIF(notes_hidden, ''), "
            "%s) WHERE user_id = %s",
            (note_id, user_id),
        )
    await notes_count()
