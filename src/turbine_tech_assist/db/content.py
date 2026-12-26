"""Content items and their attached files."""

import json
from typing import Any

from ..actions import local_now
from .core import db_session


async def content_add(
    parent_id: int | None,
    kind: str,
    title: str | None,
    body: str | None,
    user_id: int,
    status: str = "live",
) -> dict[str, Any]:
    async with db_session() as cur:
        await cur.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM library "
            "WHERE parent_id <=> %s",
            (parent_id,),
        )
        order = (await cur.fetchone())["n"]
        added_at = local_now()
        await cur.execute(
            "INSERT INTO library (parent_id, type, title, body, sort_order, "
            "added_by, added_at, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (parent_id, kind, title, body, order, user_id, added_at, status),
        )
        return {
            "id": cur.lastrowid,
            "parent_id": parent_id,
            "type": kind,
            "title": title,
            "body": body,
            "sort_order": order,
            "added_by": user_id,
            "added_at": added_at,
            "edits": [],
        }


async def content_update(
    node_id: int,
    field: str,
    value: Any,
    edited_by: int,
    edited_at: str,
    old: Any,
) -> bool:
    if field not in ("title", "body", "parent_id"):
        raise ValueError(f"Unknown content field: {field}")
    async with db_session() as cur:
        await cur.execute(
            f"""
            UPDATE library SET
                `{field}` = %s,
                edits = JSON_ARRAY_APPEND(
                    COALESCE(edits, JSON_ARRAY()),
                    '$',
                    JSON_OBJECT('by', %s, 'at', %s, 'changes', CAST(%s AS JSON))
                )
            WHERE id = %s
            """,
            (
                value,
                edited_by,
                edited_at,
                json.dumps({field: [old, value]}, ensure_ascii=False),
                node_id,
            ),
        )
        return cur.rowcount > 0


async def content_delete(node_id: int) -> bool:
    async with db_session() as cur:
        await cur.execute("DELETE FROM library WHERE id = %s", (node_id,))
        return cur.rowcount > 0


async def attachment_add(
    node_id: int, kind: str, path: str, user_id: int, status: str = "saved"
) -> dict[str, Any]:
    async with db_session() as cur:
        await cur.execute(
            "INSERT INTO attachments (node_id, type, path, status, added_by) "
            "VALUES (%s, %s, %s, %s, %s)",
            (node_id, kind, path, status, user_id),
        )
        return {
            "id": cur.lastrowid,
            "node_id": node_id,
            "type": kind,
            "path": path,
            "status": status,
            "added_by": user_id,
        }


async def attachments_remove(node_id: int) -> int:
    """Take a page's live file off it. A waiting file stays."""
    async with db_session() as cur:
        await cur.execute(
            "DELETE FROM attachments WHERE node_id = %s AND status <> 'waiting'",
            (node_id,),
        )
        return cur.rowcount
