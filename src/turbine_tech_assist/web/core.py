"""What every website page shares: request keys, sessions, forms and pages."""

import hashlib
import hmac
import html
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote, unquote

from aiohttp import web

from ..settings import SETTINGS
from ..store import DATA
from .pages import PATHS, SVG, page

SESSION_COOKIE = "turbine_tech_assist_session"
DONE_COOKIE = "turbine_tech_assist_done"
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
    label: str, name: str, value: str = "", kind: str = "text", **attrs: Any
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
    """Go back to a page with a message to show once at the top of it. The
    message goes in a short-lived cookie, so the page's address stays plain."""
    found = web.HTTPFound(f"{request.app[HOME]}{path}")
    found.set_cookie(
        DONE_COOKIE,
        quote(message),
        max_age=60,
        path=request.app[HOME],
        httponly=True,
        secure=request.headers.get("X-Forwarded-Proto", request.scheme) == "https",
        samesite="Lax",
    )
    return found


def respond(
    request: web.Request,
    title: str,
    body: str,
    status: int = 200,
    back: tuple[str, str] | None = None,
) -> web.Response:
    """A whole page, with the message a form left for it, if any, shown once.
    back is the (path under home, name) of the page above this one, shown as a
    back link."""
    message = unquote(request.cookies.get(DONE_COOKIE, ""))
    response = web.Response(
        text=page(
            title,
            (
                f"<a class='back' href='{request.app[HOME]}{back[0]}'>"
                + SVG.format(size=18, width=2.2, extra="", d=PATHS["prev"])
                + f"{html.escape(back[1])}</a>"
                if back
                else ""
            )
            + (
                f"<div class='card note'>{html.escape(message)}<button type='button' "
                "class='quiet close' aria-label='Close' "
                "onclick='this.parentNode.remove()'>✕</button></div>"
                if message
                else ""
            )
            + body,
            request.app[HOME],
            SETTINGS.name,
            token=request.get(TOKEN, ""),
            path=request.path,
            admin=bool(request.get(ADMIN)),
            waiting=len(DATA.requests["access"])
            + len(DATA.requests["admin"])
            + len(DATA.delete_requests)
            + DATA.feedback_unread
            + DATA.unread_notes.get(request.get(USER) or 0, 0)
            if request.get(OWNER)
            else 0,
            notes=(
                0
                if request.get(OWNER)
                else DATA.unread_notes.get(request.get(USER) or 0, 0)
            )
            + DATA.unseen_replies.get(request.get(USER) or 0, 0),
        ),
        content_type="text/html",
        status=status,
    )
    if message:
        response.del_cookie(DONE_COOKIE, path=request.app[HOME])
        response.headers["Cache-Control"] = "no-store"
    return response
