"""The boats crews use, with their draft."""

from .core import db_session


async def vessel_add(
    name: str, draft: float, sail_time: str | None, added_by: str
) -> int | None:
    async with db_session() as cur:
        await cur.execute(
            "INSERT IGNORE INTO vessels (name, draft, sail_time, added_by) "
            "VALUES (%s, %s, %s, %s)",
            (name, draft, sail_time, added_by),
        )
        return int(cur.lastrowid) if cur.rowcount else None


async def vessel_update(
    vessel_id: int, name: str, draft: float, sail_time: str | None
) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE vessels SET name = %s, draft = %s, sail_time = %s WHERE id = %s",
            (name, draft, sail_time, vessel_id),
        )


async def vessel_remove(vessel_id: int) -> bool:
    async with db_session() as cur:
        await cur.execute("DELETE FROM vessels WHERE id = %s", (vessel_id,))
        return bool(cur.rowcount)


async def setting_save(name: str, value: str) -> None:
    async with db_session() as cur:
        await cur.execute(
            "INSERT INTO site_settings (name, value) VALUES (%s, %s) AS new "
            "ON DUPLICATE KEY UPDATE value = new.value",
            (name, value),
        )
