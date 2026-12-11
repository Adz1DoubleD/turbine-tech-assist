"""Counts for the Stats page: what people search for, and which pages they open."""

from typing import Any

import sentry_sdk

from .core import db_session


async def stat_add(kind: str, name: str, found: int = 0) -> None:
    try:
        async with db_session() as cur:
            await cur.execute(
                "INSERT INTO stats (kind, name, hits, found) VALUES (%s, %s, 1, %s) "
                "ON DUPLICATE KEY UPDATE hits = hits + 1, found = %s, last_at = NOW()",
                (kind, name[:100], found, found),
            )
    except Exception as e:
        sentry_sdk.capture_exception(e)


async def stats_get(
    kind: str, found: bool | None = None, limit: int = 15
) -> list[dict[str, Any]]:
    async with db_session() as cur:
        await cur.execute(
            "SELECT name, hits, found, last_at FROM stats WHERE kind = %s"
            + {None: "", True: " AND found > 0", False: " AND found = 0"}[found]
            + " ORDER BY hits DESC, last_at DESC LIMIT %s",
            (kind, limit),
        )
        return list(await cur.fetchall())
