"""What every website page shares: request keys, sessions, forms and pages."""

import hashlib
import hmac
import html
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote, unquote, urlencode

from aiohttp import web

from ..push import public_key
from ..settings import SETTINGS
from ..store import DATA
from .pages import PATHS, SVG, page

SESSION_COOKIE = "turbine_tech_assist_session"
DONE_COOKIE = "turbine_tech_assist_done"
SESSION_DAYS = 30
MOST = 100
HOME = web.AppKey("home", str)
USER = web.RequestKey("user_id", int)
ACTOR = web.RequestKey("actor", SimpleNamespace)
ADMIN = web.RequestKey("is_admin", bool)
OWNER = web.RequestKey("is_owner", bool)
TOKEN = web.RequestKey("form_token", str)
DEVICE = web.RequestKey("device", dict)
FRESH = web.RequestKey("fresh_cookies", object)
OPEN_PATHS = (
    "/login",
    "/passkey/login/options",
    "/passkey/login",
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


def ask_button(
    request: web.Request,
    path: str,
    label: str,
    ask: str,
    yes: str,
    detail: str = "",
    style: str = "danger",
    safe: bool = False,
    fields: str = "",
) -> str:
    """A form whose button asks first in a popup. The popup's yes is red, or blue
    when safe: only deleting or taking something away is red. {name} in ask or
    detail is filled from that field when the popup opens."""
    return (
        form(request, f"{request.app[HOME]}{path}", fields, label)
        .replace(
            "<form ",
            f"<form data-confirm='{html.escape(ask)}' data-yes='{html.escape(yes)}' "
            + (f"data-detail='{html.escape(detail)}' " if detail else "")
            + ("data-safe " if safe else ""),
            1,
        )
        .replace(
            "<button type='submit'>",
            f"<button type='submit' class='{style}'>"
            if style
            else "<button type='submit'>",
        )
    )


def remove_button(
    request: web.Request, path: str, what: str, style: str = "danger"
) -> str:
    """A Remove button that asks first in a popup."""
    owner = request[OWNER]
    return ask_button(
        request,
        path,
        "Remove",
        f"{'Remove' if owner else 'Ask to remove'} {what}?",
        "Yes, Remove" if owner else "Yes, Ask",
        "" if owner else "Once it's approved, it's removed everywhere.",
        style,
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


def let_us_know(
    request: web.Request, question: str, title: str, came_from: str = ""
) -> str:
    """The line people who can't add things see instead of an Add button: a
    question and a Let us know link to Send Feedback, with its title filled in
    and its back link to came_from."""
    return (
        f"<p class='muted'>{question} <a href='{request.app[HOME]}feedback?new&amp;"
        + html.escape(urlencode({"title": title, "from": came_from}))
        + "'>Let us know</a></p>"
    )


def show_all(href: str, found: int, shown: int, label: str) -> str:
    """Under a list cut short at shown: a button to see up to MOST of the found,
    or, when MOST are already showing, a line asking for another word. Lists
    are found with a limit of MOST + 1, so more than MOST means there are more."""
    if found <= shown:
        return ""
    if shown < MOST:
        return (
            f"<a class='button quiet' href='{href}'>"
            + (
                f"Show the first {MOST} {label}"
                if found > MOST
                else f"Show all {found} {label}"
            )
            + "</a>"
        )
    return "<p class='muted'>Add another word to narrow it down.</p>"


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
                "class='close' aria-label='Close' "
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
            waiting=sum(len(r) for r in DATA.requests.values())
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
            push=public_key(SETTINGS.push_key),
            finger=any(
                k.get("device") == (request.get(DEVICE) or {}).get("id")
                for k in DATA.passkeys.get(request.get(USER) or 0, [])
            ),
        ),
        content_type="text/html",
        status=status,
    )
    if message:
        response.del_cookie(DONE_COOKIE, path=request.app[HOME])
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Offline"] = "no"
    return response
