"""What every website page shares: request keys, the loaded data, forms and pages."""

import hashlib
import hmac
import html
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlencode

from aiohttp import web

import turbine_tech_assist

from ..settings import SETTINGS
from .pages import page

SESSION_COOKIE = "turbine_tech_assist_session"
SESSION_DAYS = 30
HOME = web.AppKey("home", str)
USER = web.RequestKey("user_id", int)
ACTOR = web.RequestKey("actor", SimpleNamespace)
ADMIN = web.RequestKey("is_admin", bool)
OWNER = web.RequestKey("is_owner", bool)
TOKEN = web.RequestKey("form_token", str)
OPEN_PATHS = (
    "/login",
    "/signup",
    "/verify",
    "/forgot",
    "/reset",
    "/manifest.webmanifest",
    "/sw.js",
    "/icon-192.png",
    "/icon-512.png",
    "/apple-touch-icon.png",
)


def bot_data() -> dict:
    """The Turbine Tech Assist's loaded codes, parts, users and requests."""
    site = turbine_tech_assist.application
    return site.bot_data if site is not None else {}


def signature(text: str) -> str:
    """A signature only this server can make, for session cookies and form tokens."""
    key = hashlib.sha256(
        f"Turbine Tech Assist-web:{SETTINGS.secret_key}".encode()
    ).digest()
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def form(request: web.Request, action: str, fields: str, button: str) -> str:
    """A POST form with its anti-forgery token and a submit button."""
    return (
        f"<form method='post' action='{html.escape(action)}'"
        " enctype='multipart/form-data'>"
        f"<input type='hidden' name='csrf' value='{request[TOKEN]}'>"
        f"{fields}<button type='submit'>{button}</button></form>"
    )


def field(
    label: str, name: str, value: str = "", kind: str = "input", **attrs: Any
) -> str:
    """A labelled form field: an input, or a textarea when kind is "textarea"."""
    extra = "".join(
        f" {k.replace('_', '-')}" if v is True else f" {k.replace('_', '-')}='{v}'"
        for k, v in attrs.items()
        if v is not False
    )
    box = (
        f"<textarea name='{name}'{extra}>{html.escape(value)}</textarea>"
        if kind == "textarea"
        else f"<input type='{kind}' name='{name}' value='{html.escape(value)}'{extra}>"
    )
    return f"<label>{html.escape(label)}{box}</label>"


def done(request: web.Request, path: str, message: str) -> web.HTTPFound:
    """Go back to a page with a message to show at the top of it."""
    joiner = "&" if "?" in path else "?"
    return web.HTTPFound(
        f"{request.app[HOME]}{path}{joiner}" + urlencode({"done": message})
    )


def respond(
    request: web.Request, title: str, body: str, status: int = 200
) -> web.Response:
    """A whole page, with the message a form left for it, if any."""
    message = request.query.get("done", "")
    return web.Response(
        text=page(
            title,
            (f"<div class='card note'>{html.escape(message)}</div>" if message else "")
            + body,
            request.app[HOME],
            SETTINGS.name,
            token=request.get(TOKEN, ""),
            path=request.path,
            admin=bool(request.get(ADMIN)),
        ),
        content_type="text/html",
        status=status,
    )
