"""Where each person is logged in (their devices) and their fingerprint keys,
kept as two columns on users."""

import json
from typing import Any

from .core import db_session


async def devices_save(user_id: int, devices: list[dict[str, Any]]) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET devices = %s WHERE user_id = %s",
            (json.dumps(devices) if devices else None, user_id),
        )


async def passkeys_save(user_id: int, passkeys: list[dict[str, Any]]) -> None:
    async with db_session() as cur:
        await cur.execute(
            "UPDATE users SET passkeys = %s WHERE user_id = %s",
            (json.dumps(passkeys) if passkeys else None, user_id),
        )
