"""Submissions waiting for an admin: new rows saved with status 'waiting', and
edits of live rows kept in their pending column until decided."""

import json
from typing import Any

from .core import db_session

TABLES = {
    "code": ("codes", "id"),
    "part": ("parts", "id"),
    "task_list": ("task_lists", "number"),
    "library": ("library", "id"),
    "file": ("attachments", "id"),
}


async def status_set(kind: str, keys: list[Any], status: str) -> None:
    """Mark rows live, or waiting."""
    if not keys:
        return
    table, key = TABLES[kind]
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE {table} SET status = %s WHERE {key} IN ("
            + ",".join(["%s"] * len(keys))
            + ")",
            (status, *keys),
        )


async def pending_set(
    kind: str, key_value: Any, pending: dict[str, Any] | None
) -> None:
    """Keep a waiting edit on a live row, or clear it (None)."""
    table, key = TABLES[kind]
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE {table} SET pending = %s WHERE {key} = %s",
            (
                json.dumps(pending, ensure_ascii=False, default=str)
                if pending
                else None,
                key_value,
            ),
        )


async def mark_undo(kind: str, key_value: Any) -> None:
    """Mark a row's newest edit as an undo, so it isn't counted as anyone's
    contribution."""
    table, key = TABLES[kind]
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE {table} SET edits = JSON_SET(edits, "
            "CONCAT('$[', JSON_LENGTH(edits) - 1, '].undo'), TRUE) "
            f"WHERE {key} = %s AND JSON_LENGTH(edits) > 0",
            (key_value,),
        )


async def waiting_update(kind: str, key_value: Any, values: dict[str, Any]) -> None:
    """Change a waiting new row in place: it isn't live, so there's no history."""
    table, key = TABLES[kind]
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE {table} SET "
            + ", ".join(f"`{field}` = %s" for field in values)
            + f" WHERE {key} = %s AND status = 'waiting'",
            (*values.values(), key_value),
        )


async def waiting_delete(kind: str, keys: list[Any]) -> None:
    """Delete declined or withdrawn new rows. Library rows go children first,
    so pass them deepest first."""
    table, key = TABLES[kind]
    async with db_session() as cur:
        for value in keys:
            await cur.execute(
                f"DELETE FROM {table} WHERE {key} = %s AND status = 'waiting'",
                (value,),
            )
