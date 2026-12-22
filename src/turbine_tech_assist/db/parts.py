"""Saving spare parts."""

import json
from typing import Any

from .core import db_session


async def part_add(
    part_no: str,
    description: str,
    added_by: int | None = None,
    stock_no: str | None = None,
    location: str | None = None,
    status: str = "live",
) -> int | None:
    async with db_session() as cur:
        await cur.execute(
            "INSERT IGNORE INTO parts "
            "(part_no, stock_no, location, description, added_by, status) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                part_no,
                stock_no or None,
                location or None,
                description,
                added_by,
                status,
            ),
        )
        return cur.lastrowid if cur.rowcount else None


async def part_update(
    part_id: int | str,
    values: dict[str, Any],
    edited_by: int | None = None,
    edited_at: str | None = None,
    old: dict[str, Any] | None = None,
) -> bool:
    """Save new values for one or more fields, as one edit in its history."""
    unknown = set(values) - {"part_no", "stock_no", "location", "description"}
    if unknown or not values:
        raise ValueError(f"Unknown part fields: {sorted(unknown)}")
    columns = ", ".join(f"`{field}` = %s" for field in values)
    params: list[Any] = list(values.values())
    if edited_by:
        columns += (
            ", edits = JSON_ARRAY_APPEND(COALESCE(edits, JSON_ARRAY()), '$', "
            "JSON_OBJECT('by', %s, 'at', %s, 'changes', CAST(%s AS JSON)))"
        )
        changes = {f: [(old or {}).get(f), v] for f, v in values.items()}
        params += [edited_by, edited_at, json.dumps(changes, ensure_ascii=False)]
    async with db_session() as cur:
        await cur.execute(
            f"UPDATE parts SET {columns} WHERE id = %s", (*params, part_id)
        )
    return True
