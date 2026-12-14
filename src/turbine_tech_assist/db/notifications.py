"""Notifications on the website, one row each: a change (kind added, edited or
deleted), or news about one person's own account (account, with user_id). Who
sees a change is worked out when it's read, from each person's switches
(users.alerts, ALERTS when they haven't chosen): its kind has to be switched on,
and nobody sees their own change (by_id). Account news always shows. Each person
has two marks, the newest change they've cleared (changes_seen) and the newest
other notification (notes_seen), plus the ones above those marks they've cleared
one at a time (notes_hidden); only ones
from after they joined count. Requests and feedback aren't kept here; they show
from their own tables while they wait."""

from typing import Any

from ..settings import SETTINGS
from ..store import DATA
from .core import db_session

CHANGES = frozenset({"added", "edited", "deleted"})
ALERTS = frozenset({"replies"})
FOR_THEM = (
    "n.sent_at >= u.created_at AND (n.user_id = u.user_id OR (n.user_id IS NULL "
    "AND NOT n.by_id <=> u.user_id AND FIND_IN_SET(n.kind, COALESCE(u.alerts, %s))))"
)
NEW = (
    "n.id > IF(n.kind IN ('added', 'edited', 'deleted'), "
    "COALESCE(u.changes_seen, 0), COALESCE(u.notes_seen, 0)) "
    "AND NOT FIND_IN_SET(n.id, COALESCE(u.notes_hidden, ''))"
)


async def notes_count() -> None:
    """Count each person's new notifications."""
    owner = int(SETTINGS.owner_id or 0)
    async with db_session() as cur:
        await cur.execute(
            "SELECT u.user_id, COUNT(*) AS n FROM users u JOIN notifications n "
            f"ON {NEW} AND {FOR_THEM} "
            "WHERE u.is_approved = 1 OR u.is_admin = 1 OR u.user_id = %s "
            "GROUP BY u.user_id",
            (",".join(sorted(ALERTS)), owner),
        )
        DATA.unread_notes = {
            int(r["user_id"]): int(r["n"]) for r in await cur.fetchall()
        }


async def notes_add(
    kind: str,
    text: str,
    path: str = "",
    undo_ref: str | None = None,
    user_id: int | None = None,
    by_id: int | None = None,
) -> int:
    """Add a notification. The first line of text is its title; path is the
    page it opens, under home; undo_ref is the owner's undo reference. Returns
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


async def push_targets(note_id: int) -> list[dict[str, Any]]:
    """Everyone with a phone set up who will see this notification on the
    site, with their phones (push) and the notification's text and path."""
    owner = int(SETTINGS.owner_id or 0)
    async with db_session() as cur:
        await cur.execute(
            "SELECT u.user_id, u.push, n.text, n.path FROM notifications n "
            f"JOIN users u ON n.id = %s AND {FOR_THEM} "
            "WHERE u.push IS NOT NULL "
            "AND (u.is_approved = 1 OR u.is_admin = 1 OR u.user_id = %s)",
            (note_id, ",".join(sorted(ALERTS)), owner),
        )
        return list(await cur.fetchall())


async def push_people(key: str | None, user_ids: list[int]) -> list[dict[str, Any]]:
    """Which of these people have a phone set up and, unless key is None (for
    things that always notify, like requests), that switch on."""
    if not user_ids:
        return []
    async with db_session() as cur:
        await cur.execute(
            "SELECT user_id, push FROM users WHERE push IS NOT NULL AND user_id IN ("
            + ",".join(["%s"] * len(user_ids))
            + ") AND (%s IS NULL OR FIND_IN_SET(%s, COALESCE(alerts, %s)))",
            (*user_ids, key, key, ",".join(sorted(ALERTS))),
        )
        return list(await cur.fetchall())


async def notes_get(user_id: int, limit: int = 50) -> list[dict[str, Any]]:
    """One person's notifications they haven't dismissed, newest first, with
    who made each change."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT n.id, n.kind, n.text, n.path, n.undo_ref, n.sent_at, "
            "b.name AS by_name FROM users u "
            f"JOIN notifications n ON {NEW} AND {FOR_THEM} "
            "LEFT JOIN users b ON b.user_id = n.by_id "
            "WHERE u.user_id = %s ORDER BY n.id DESC LIMIT %s",
            (",".join(sorted(ALERTS)), user_id, limit),
        )
        return list(await cur.fetchall())


async def notes_read(user_id: int, newest: int, changes: bool) -> None:
    """Dismiss a person's changes, or their other notifications, up to the
    newest one they were shown."""
    column = "changes_seen" if changes else "notes_seen"
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE users SET {column} = GREATEST(COALESCE({column}, 0), %s) "
            "WHERE user_id = %s",
            (newest, user_id),
        )
        await cur.execute(
            "UPDATE users u SET u.notes_hidden = (SELECT GROUP_CONCAT(n.id) "
            "FROM notifications n WHERE FIND_IN_SET(n.id, u.notes_hidden) AND "
            "n.id > IF(n.kind IN ('added', 'edited', 'deleted'), "
            "COALESCE(u.changes_seen, 0), COALESCE(u.notes_seen, 0))) "
            "WHERE u.user_id = %s AND u.notes_hidden IS NOT NULL",
            (user_id,),
        )
    await notes_count()


async def deletes_count() -> dict[int, int]:
    """How many things each person has deleted, or asked the owner to delete
    and had deleted. Deleted rows are gone, so their notifications are the only
    record of it: keep the deleted ones if old notifications are ever cleared
    out."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT by_id, COUNT(*) AS n FROM notifications "
            "WHERE kind = 'deleted' AND by_id IS NOT NULL GROUP BY by_id"
        )
        return {int(r["by_id"]): int(r["n"]) for r in await cur.fetchall()}


async def deletes_get(user_id: int) -> list[dict[str, Any]]:
    """What one person has deleted, from the notifications it left behind."""
    async with db_session() as cur:
        await cur.execute(
            "SELECT text, sent_at FROM notifications "
            "WHERE kind = 'deleted' AND by_id = %s ORDER BY id",
            (user_id,),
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
