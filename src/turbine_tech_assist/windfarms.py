"""Offshore wind farms around the UK and Europe from EMODnet Human Activities:
each operating or building farm's outline, name, status, size and turbine count,
for the site map. EMODnet updates it about once a year, so it's asked for at most
once a month and kept in site_settings, so restarts don't ask again.

Pages never wait for EMODnet: the map gets what's saved, and stale or missing data
is fetched in the background for next time. When EMODnet doesn't answer, the
next try waits 10 minutes, then twice as long each time, up to 6 hours."""

import asyncio
import json
import logging
import time
from typing import Any

import aiohttp
import sentry_sdk

from .db import setting_save
from .store import DATA

FARMS_URL = (
    "https://ows.emodnet-humanactivities.eu/wfs?service=WFS&version=1.1.0"
    "&request=GetFeature&typeName=emodnet:windfarmspoly"
    "&outputFormat=application/json&srsName=EPSG:4326"
    "&bbox=-12,48,16,64,EPSG:4326"
)
SHOWN = ("Production", "Construction")
NAME = "windfarms"
SAVE_FOR = 30 * 24 * 3600
RETRY_FIRST = 600
RETRY_MOST = 6 * 3600
FAILS: dict[str, int] = {}
RUNNING: dict[str, asyncio.Task[None]] = {}


async def _fetch() -> None:
    try:
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s,
            s.get(FARMS_URL, raise_for_status=True) as r,
        ):
            features = (await r.json(content_type=None))["features"]
        farms = []
        for f in features:
            p = f.get("properties") or {}
            if p.get("status") not in SHOWN or not f.get("geometry"):
                continue
            polygons = f["geometry"]["coordinates"]
            if f["geometry"]["type"] == "Polygon":
                polygons = [polygons]
            rings = []
            for polygon in polygons:
                ring: list[list[float]] = []
                for lon, lat, *_ in polygon[0]:
                    point = [round(lat, 3), round(lon, 3)]
                    if not ring or ring[-1] != point:
                        ring.append(point)
                if len(ring) > 2:
                    rings.append(ring)
            if rings:
                farms.append(
                    {
                        "name": p.get("name") or "",
                        "status": p["status"],
                        "mw": p.get("power_mw"),
                        "turbines": p.get("n_turbines"),
                        "rings": rings,
                    }
                )
    except Exception as e:
        if isinstance(e, (aiohttp.ClientError, TimeoutError)):
            logging.warning("Turbine Tech Assist EMODnet didn't answer: %r", e)
        else:
            sentry_sdk.capture_exception(e)
        FAILS[NAME] = FAILS.get(NAME, 0) + 1
        DATA.map_layers[NAME] = (
            time.time()
            - SAVE_FOR
            + min(RETRY_FIRST * 2 ** (FAILS[NAME] - 1), RETRY_MOST),
            DATA.map_layers.get(NAME, (0.0, []))[1],
        )
        return
    FAILS.pop(NAME, None)
    DATA.map_layers[NAME] = (time.time(), farms)
    try:
        await setting_save(
            "map:" + NAME, json.dumps({"at": DATA.map_layers[NAME][0], "data": farms})
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)


def get_windfarms() -> list[dict[str, Any]]:
    """Every operating or building offshore wind farm: {"name", "status", "mw",
    "turbines", "rings": [[[lat, lon], ...], ...]}, as last fetched; empty until
    the first fetch finishes. A stale or missing list is fetched in the
    background."""
    saved = DATA.map_layers.get(NAME, (0.0, []))
    if time.time() - saved[0] > SAVE_FOR and NAME not in RUNNING:
        RUNNING[NAME] = asyncio.get_running_loop().create_task(_fetch())
        RUNNING[NAME].add_done_callback(lambda _: RUNNING.pop(NAME, None))
    return list(saved[1])
