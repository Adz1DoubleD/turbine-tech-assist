"""Replacing the turbine list."""

from typing import Any

from .core import db_session

WTG_MARKS = ("aviation_light", "navigation_light", "fog_horn", "wave_radar")
WTG_FIELDS = ("serial", "ip", "latitude", "longitude", *WTG_MARKS, "bank_height")


async def wtgs_replace(turbines: list[dict[str, Any]]) -> None:
    async with db_session() as cur:
        await cur.execute("START TRANSACTION")
        try:
            await cur.execute("DELETE FROM wtgs")
            for order, t in enumerate(turbines, 1):
                await cur.execute(
                    f"INSERT INTO wtgs (wtg, {', '.join(WTG_FIELDS)}, sort_order) "
                    f"VALUES (%s, {', '.join(['%s'] * len(WTG_FIELDS))}, %s)",
                    (
                        t["wtg"],
                        *(
                            int(bool(t.get(f))) if f in WTG_MARKS else t.get(f)
                            for f in WTG_FIELDS
                        ),
                        order,
                    ),
                )
            await cur.execute("COMMIT")
        except Exception:
            await cur.execute("ROLLBACK")
            raise


async def wtg_bank_set(wtg: str, bank_height: float | None) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE wtgs SET bank_height = %s WHERE wtg = %s", (bank_height, wtg)
        )
