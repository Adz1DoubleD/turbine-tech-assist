"""Saving task lists."""

import json
from typing import Any

from .core import db_session


async def task_lists_replace(task_lists: list[dict[str, Any]]) -> None:
    """Replace every live task list with an imported list. Waiting ones aren't
    touched; the import is refused while any wait."""
    async with db_session() as cur:
        await cur.execute("START TRANSACTION")
        try:
            await cur.execute("DELETE FROM task_lists WHERE status = 'live'")
            for t in task_lists:
                await cur.execute(
                    "INSERT INTO task_lists (number, name) VALUES (%s, %s)",
                    (t["number"], t["name"]),
                )
            await cur.execute("COMMIT")
        except Exception:
            await cur.execute("ROLLBACK")
            raise


async def task_list_add(
    number: int, name: str, added_by: int | None = None, status: str = "live"
) -> bool:
    async with db_session() as cur:
        await cur.execute(
            "INSERT IGNORE INTO task_lists (number, name, added_by, status) "
            "VALUES (%s, %s, %s, %s)",
            (number, name, added_by, status),
        )
        return bool(cur.rowcount)


async def task_list_update(
    number: int, name: str, edited_by: int, edited_at: str, old: str
) -> bool:
    """Save a task list's new name as one edit in its history."""
    async with db_session() as cur:
        await cur.execute(
            "UPDATE task_lists SET name = %s, edits = JSON_ARRAY_APPEND("
            "COALESCE(edits, JSON_ARRAY()), '$', JSON_OBJECT('by', %s, 'at', %s, "
            "'changes', CAST(%s AS JSON))) WHERE number = %s",
            (
                name,
                edited_by,
                edited_at,
                json.dumps({"name": [old, name]}, ensure_ascii=False),
                number,
            ),
        )
        return cur.rowcount > 0
