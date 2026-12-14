"""Each login is a device: the session cookie names the device and a one-off
session id, so logging a device out works straight away. Logins from before
devices existed are moved over on their next visit, without logging anyone out."""

import hmac
import secrets
import time
from datetime import date
from typing import Any

from aiohttp import web

from ..db import devices_save
from ..store import DATA
from .core import HOME, SESSION_COOKIE, SESSION_DAYS, signature

DEVICE_COOKIE = "turbine_tech_assist_device"
SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android phone"),
    ("Windows", "Windows PC"),
    ("Mac OS", "Mac"),
    ("CrOS", "Chromebook"),
    ("Linux", "Linux PC"),
)
BROWSERS = (
    ("EdgA", "Edge"),
    ("Edg/", "Edge"),
    ("SamsungBrowser", "Samsung Internet"),
    ("Firefox", "Firefox"),
    ("FxiOS", "Firefox"),
    ("CriOS", "Chrome"),
    ("Chrome", "Chrome"),
    ("Safari", "Safari"),
)


def device_name(agent: str) -> str:
    """A plain name for the device, from what the browser says it is."""
    system = next((n for w, n in SYSTEMS if w in agent), "Device")
    browser = next((n for w, n in BROWSERS if w in agent), "")
    return f"{system} · {browser}" if browser else system


def read(request: web.Request) -> dict[str, Any] | None:
    """The logged-in person and device from the session cookie, or None. A login
    from before devices existed comes back with no device, ready to move over."""
    parts = (request.cookies.get(SESSION_COOKIE) or "").split(".")
    if len(parts) == 6:
        uid, device, nonce, expiry, name, signed = parts
        body = f"{uid}.{device}.{nonce}.{expiry}.{name}"
    elif len(parts) == 4:
        uid, expiry, name, signed = parts
        device = nonce = ""
        body = f"{uid}.{expiry}.{name}"
    else:
        return None
    if not (
        uid.isdigit()
        and expiry.isdigit()
        and int(expiry) > time.time()
        and hmac.compare_digest(signature(body), signed)
        and int(uid) in DATA.names
    ):
        return None
    found = None
    if device:
        found = next(
            (
                d
                for d in DATA.devices.get(int(uid), [])
                if d.get("id") == device and d.get("session") == nonce
            ),
            None,
        )
        if found is None:
            return None
    return {"uid": int(uid), "device": found, "expiry": expiry, "name": name}


async def save(uid: int, devices: list[dict[str, Any]]) -> None:
    await devices_save(uid, devices)
    if devices:
        DATA.devices[uid] = devices
    else:
        DATA.devices.pop(uid, None)


async def start(
    request: web.Request,
    response: web.StreamResponse,
    uid: int,
    name: str,
    device: str = "",
    expiry: str = "",
) -> str:
    """Log this device in: reuse its entry if it had one, or add it. Returns
    the device's id."""
    known = {d["id"]: d for d in DATA.devices.get(uid, [])}
    if device not in known:
        kept, _, signed = (request.cookies.get(DEVICE_COOKIE) or "").partition(".")
        device = (
            kept
            if kept in known
            and hmac.compare_digest(signed, signature(f"device:{uid}:{kept}"))
            else ""
        )
    today = date.today().isoformat()
    nonce = secrets.token_urlsafe(9)
    if device:
        devices = [
            {**d, "session": nonce, "used": today} if d["id"] == device else d
            for d in known.values()
        ]
    else:
        device = secrets.token_urlsafe(9)
        devices = [
            *known.values(),
            {
                "id": device,
                "name": device_name(request.headers.get("User-Agent", "")),
                "added": today,
                "used": today,
                "session": nonce,
            },
        ]
    await save(uid, devices)
    expiry = expiry or str(int(time.time()) + SESSION_DAYS * 86400)
    body = f"{uid}.{device}.{nonce}.{expiry}.{name}"
    secure = request.headers.get("X-Forwarded-Proto", request.scheme) == "https"
    for cookie, value, days in (
        (SESSION_COOKIE, f"{body}.{signature(body)}", SESSION_DAYS),
        (
            DEVICE_COOKIE,
            f"{device}.{signature(f'device:{uid}:{device}')}",
            400,
        ),
    ):
        response.set_cookie(
            cookie,
            value,
            max_age=days * 86400,
            path=request.app[HOME],
            httponly=True,
            secure=secure,
            samesite="Lax",
        )
    return device


async def end(uid: int, device: str) -> None:
    """Log this device out, keeping it on the list for next time."""
    await save(
        uid,
        [
            {k: v for k, v in d.items() if k != "session"} if d["id"] == device else d
            for d in DATA.devices.get(uid, [])
        ],
    )


async def seen(uid: int, device: dict[str, Any]) -> None:
    """Note a device is being used today, at most once a day."""
    today = date.today().isoformat()
    if device.get("used") != today:
        await save(
            uid,
            [
                {**d, "used": today} if d["id"] == device["id"] else d
                for d in DATA.devices.get(uid, [])
            ],
        )
