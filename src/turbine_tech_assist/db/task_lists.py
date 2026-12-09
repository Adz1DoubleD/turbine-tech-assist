"""Replacing the task list."""

from typing import Any

from .core import db_session


async def task_lists_replace(task_lists: list[dict[str, Any]]) -> None:
    async with db_session() as cur:
        await cur.execute("START TRANSACTION")
        try:
            await cur.execute("DELETE FROM task_lists")
            for t in task_lists:
                await cur.execute(
                    "INSERT INTO task_lists (number, name) VALUES (%s, %s)",
                    (t["number"], t["name"]),
                )
            await cur.execute("COMMIT")
        except Exception:
            await cur.execute("ROLLBACK")
            raise


async def task_list_add(number: int, name: str) -> bool:
    async with db_session() as cur:
        await cur.execute(
            "INSERT IGNORE INTO task_lists (number, name) VALUES (%s, %s)",
            (number, name),
        )
        return bool(cur.rowcount)
