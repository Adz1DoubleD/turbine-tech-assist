"""Each login is a device: the session cookie names the device and a one-off
session id, so logging a device out works straight away. Logins from before
devices existed are moved over on their next visit, without logging anyone out."""

import base64
import hmac
import html
import json
import secrets
import time
from datetime import date
from types import SimpleNamespace
from typing import Any

from aiohttp import web

from .actions import local_now
from .actions.users import register
from .core import (
    DEVICE,
    HOME,
    SESSION_COOKIE,
    SESSION_DAYS,
    USER,
    ask_button,
    form,
    signature,
)
from .db import devices_save, passkeys_save, push_forget
from .settings import SETTINGS
from .store import DATA

DEVICE_COOKIE = "turbine_tech_assist_device"
SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Windows", "Windows"),
    ("Mac OS", "Mac"),
    ("CrOS", "Chromebook"),
    ("Linux", "Linux"),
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


async def save_keys(uid: int, keys: list[dict[str, Any]]) -> None:
    await passkeys_save(uid, keys)
    if keys:
        DATA.passkeys[uid] = keys
    else:
        DATA.passkeys.pop(uid, None)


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
    today = local_now().date().isoformat()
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


async def log_in(
    request: web.Request, response: web.StreamResponse, account: Any, device: str = ""
) -> None:
    """Log someone in on this device, by password or fingerprint."""
    uid = int(account["user_id"])
    DATA.names[uid] = account["name"]
    user = SimpleNamespace(id=uid, username=None, full_name=account["name"])
    await register(user)
    name = base64.urlsafe_b64encode(
        json.dumps([user.username, user.full_name]).encode()
    ).decode()
    await start(request, response, uid, name, device)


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
    today = local_now().date().isoformat()
    if device.get("used") != today:
        await save(
            uid,
            [
                {**d, "used": today} if d["id"] == device["id"] else d
                for d in DATA.devices.get(uid, [])
            ],
        )


def used_text(device: dict[str, Any]) -> str:
    used = str(device.get("used", ""))
    if not used:
        return ""
    when = date.fromisoformat(used)
    gap = (local_now().date() - when).days
    if gap <= 0:
        return "Used today"
    if gap == 1:
        return "Used yesterday"
    return f"Used {when.day} {when:%b}"


async def section(request: web.Request) -> str:
    """My Devices on Profile: this device with its notifications, fingerprint
    and Log Out, then every other device with Log Out."""
    home = request.app[HOME]
    uid = request[USER]
    this = request.get(DEVICE) or {}
    others = [d for d in DATA.devices.get(uid, []) if d.get("id") != this.get("id")]

    def row(label: str, sub: str, buttons: str) -> str:
        return (
            "<li><div class='actions'><span class='grow'>"
            f"{html.escape(label)}<span class='sub'>{html.escape(sub)}</span></span>"
            f"{buttons}</div></li>"
        )

    finger = any(k.get("device") == this.get("id") for k in DATA.passkeys.get(uid, []))
    return (
        "<h2>My Devices</h2><ul class='list'>"
        + row(
            this.get("name", "This device"),
            " · ".join(x for x in ("This device", used_text(this)) if x),
            "<a class='button quiet small' href='"
            f"{home}devices/{html.escape(str(this.get('id', '')))}/rename' "
            "data-ask='Rename device' data-field='Name' data-max='40' "
            f"data-value='{html.escape(str(this.get('name', '')))}' "
            "data-yes='Save'>Rename</a>",
        )
        + (
            "<li id='push-row' hidden><div class='actions'><span class='grow'>"
            "Notifications</span><span class='muted'></span>"
            "<button type='button' class='small' data-push='on'>Turn On</button>"
            "</div></li>"
            if SETTINGS.push_key
            else ""
        )
        + "<li id='finger-row' hidden><div class='actions'><span class='grow'>"
        f"Fingerprint or Face ID</span><span class='muted'>{'On' if finger else 'Off'}"
        f"</span><button type='button' class='{'quiet small' if finger else 'small'}'>"
        f"{'Turn Off' if finger else 'Turn On'}</button></div></li>"
        + "<li><div class='actions'><span class='grow'>Log Out on This Device</span>"
        + form(request, f"{home}logout", "", "Log Out").replace(
            "<button type='submit'>", "<button type='submit' class='quiet small'>"
        )
        + "</div></li></ul>"
        + (
            "<ul class='list'>"
            + "".join(
                row(
                    d.get("name", "Device"),
                    used_text(d),
                    ask_button(
                        request,
                        f"devices/{d['id']}/remove",
                        "Log Out",
                        f"Log out {d.get('name', 'Device')}?",
                        "Log Out",
                        "It's logged out straight away, and its fingerprint and "
                        "notifications are removed.",
                        "quiet small",
                        safe=True,
                    ),
                )
                for d in others
            )
            + "<li><div class='actions'><span class='grow'>All other devices</span>"
            + ask_button(
                request,
                "devices/others/remove",
                "Log Out All",
                "Log out everywhere else?",
                "Log Out All",
                "Every device except this one is logged out, and their fingerprints "
                "and notifications are removed.",
                "quiet small",
                safe=True,
            )
            + "</div></li></ul>"
            if others
            else ""
        )
    )


async def forget(uid: int, gone: set[str]) -> None:
    """Log devices out for good, with their fingerprints and notifications."""
    await save(uid, [d for d in DATA.devices.get(uid, []) if d.get("id") not in gone])
    keys = [k for k in DATA.passkeys.get(uid, []) if k.get("device") not in gone]
    if keys != DATA.passkeys.get(uid, []):
        await save_keys(uid, keys)
    await push_forget(uid, gone)


async def remove(request: web.Request) -> web.Response:
    """Log out another device, or every device except this one."""
    uid = request[USER]
    this = (request.get(DEVICE) or {}).get("id")
    every = {d["id"] for d in DATA.devices.get(uid, [])}
    which = request.match_info["id"]
    gone = every - {this} if which == "others" else {which} & every
    await forget(uid, gone)
    raise web.HTTPFound(request.app[HOME] + "profile")


async def rename(request: web.Request) -> web.Response:
    """Give a device your own name."""
    uid = request[USER]
    which = request.match_info["id"]
    device = next((d for d in DATA.devices.get(uid, []) if d.get("id") == which), None)
    if device is None:
        raise web.HTTPNotFound()
    name = str((await request.post()).get("name", "")).strip()[:40]
    if name:
        await save(
            uid,
            [
                {**d, "name": name} if d.get("id") == which else d
                for d in DATA.devices.get(uid, [])
            ],
        )
    raise web.HTTPFound(request.app[HOME] + "profile")
