"""The troubleshooter as a website, behind Log in with Telegram."""

import hashlib
import hmac
import html
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import quote

import sentry_sdk
from aiohttp import web

import turbine_troubleshooter

from ..helpers import find_codes, find_parts, find_wtg, is_owner
from ..settings import SETTINGS
from .pages import markdown, page

SESSION_COOKIE = "troubleshooter_session"
SESSION_DAYS = 30
LOGIN_MAX_AGE = 86400
HOME = web.AppKey("home", str)
USER = web.RequestKey("user_id", int)
OPEN_PATHS = ("/login",)


def add_web_routes(app: web.Application, prefix: str = "/troubleshooter") -> None:
    """Add the troubleshooter website to a host's aiohttp app, under prefix.

    People log in with Telegram and see it only if the bot has approved them.
    Link the bot to the site's domain with BotFather's /setdomain first.
    """
    prefix = "/" + prefix.strip("/")
    site = web.Application(middlewares=[_signed_in])
    site[HOME] = prefix + "/"
    site.router.add_get("/", _home)
    site.router.add_get("/login", _login)
    site.router.add_post("/logout", _logout)
    site.router.add_get("/codes", _codes)
    site.router.add_get("/codes/{id}", _code)
    site.router.add_get("/parts", _parts)
    site.router.add_get("/menu/{id}", _menu)
    site.router.add_get("/wtg", _wtg)
    site.router.add_get("/io", _io_boards)
    site.router.add_get("/io/{board}", _io_board)
    site.router.add_get("/files/{id}", _file)
    site.on_response_prepare.append(_headers)

    async def to_home(request: web.Request) -> web.Response:
        raise web.HTTPFound(prefix + "/")

    app.router.add_get(prefix, to_home)
    app.add_subapp(prefix, site)


def _bot_data() -> dict:
    bot = turbine_troubleshooter.application
    return bot.bot_data if bot is not None else {}


def _html(
    request: web.Request, title: str, body: str, status: int = 200
) -> web.Response:
    bot = turbine_troubleshooter.application
    name = bot.bot.username if bot is not None else ""
    return web.Response(
        text=page(
            title,
            body,
            request.app[HOME],
            SETTINGS.name,
            signed_in=USER in request,
            footer=(
                "This website is read-only. To add or fix something, use "
                f"<a href='https://t.me/{quote(name)}'>@{html.escape(name)}</a> "
                "in Telegram."
                if USER in request and name
                else ""
            ),
        ),
        content_type="text/html",
        status=status,
    )


@web.middleware
async def _signed_in(
    request: web.Request,
    handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
) -> web.StreamResponse:
    try:
        if request.match_info.route.resource is None or any(
            request.path == request.app[HOME].rstrip("/") + p for p in OPEN_PATHS
        ):
            return await handler(request)

        user_id, _, rest = (request.cookies.get(SESSION_COOKIE) or "").partition(".")
        expires, _, signature = rest.partition(".")
        signed = hmac.new(
            hashlib.sha256(f"troubleshooter-web:{SETTINGS.token}".encode()).digest(),
            f"{user_id}.{expires}".encode(),
            hashlib.sha256,
        ).hexdigest()
        if not (
            user_id.isdigit()
            and expires.isdigit()
            and int(expires) > time.time()
            and hmac.compare_digest(signed, signature)
        ):
            return await _login(request)

        uid = int(user_id)
        data = _bot_data()
        if not (
            is_owner(uid)
            or uid in data.get("troubleshooter_admins", {})
            or uid in data.get("troubleshooter_approved", set())
        ):
            request[USER] = uid
            bot = turbine_troubleshooter.application
            name = bot.bot.username if bot is not None else ""
            return _html(
                request,
                "Not approved yet",
                "<h1>Not approved yet</h1><div class='card'>"
                "You're logged in, but you haven't been given access. "
                f"Open <a href='https://t.me/{quote(name)}'>@{html.escape(name)}</a> "
                "in Telegram and ask for access, then come back here.</div>",
                403,
            )

        request[USER] = uid
        return await handler(request)
    except web.HTTPException:
        raise
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return _html(
            request,
            "Something went wrong",
            "<h1>Something went wrong</h1><div class='card'>It's been logged. "
            "Please try again.</div>",
            500,
        )


async def _headers(request: web.Request, response: web.StreamResponse) -> None:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers.setdefault("Cache-Control", "private, no-store")


async def _login(request: web.Request) -> web.Response:
    home = request.app[HOME]
    params = dict(request.query)
    given = params.pop("hash", "")
    if given:
        check = "\n".join(f"{k}={params[k]}" for k in sorted(params))
        expected = hmac.new(
            hashlib.sha256((SETTINGS.token or "").encode()).digest(),
            check.encode(),
            hashlib.sha256,
        ).hexdigest()
        auth_date = params.get("auth_date", "")
        if (
            hmac.compare_digest(expected, given)
            and params.get("id", "").isdigit()
            and auth_date.isdigit()
            and time.time() - int(auth_date) < LOGIN_MAX_AGE
        ):
            expires = int(time.time()) + SESSION_DAYS * 86400
            value = f"{params['id']}.{expires}"
            signature = hmac.new(
                hashlib.sha256(
                    f"troubleshooter-web:{SETTINGS.token}".encode()
                ).digest(),
                value.encode(),
                hashlib.sha256,
            ).hexdigest()
            response = web.HTTPFound(home)
            response.set_cookie(
                SESSION_COOKIE,
                f"{value}.{signature}",
                max_age=SESSION_DAYS * 86400,
                path=home,
                httponly=True,
                secure=request.headers.get("X-Forwarded-Proto", request.scheme)
                == "https",
                samesite="Lax",
            )
            raise response

    bot = turbine_troubleshooter.application
    name = bot.bot.username if bot is not None else ""
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    auth_url = f"{proto}://{request.host}{home}login"
    failed = (
        "<p class='muted'>That login didn't work or has expired. Please try again.</p>"
        if given
        else ""
    )
    return _html(
        request,
        f"{SETTINGS.name} login",
        f"<h1>Log in</h1><div class='card'><p>Log in with your Telegram account. "
        "You'll see the same things you can see in the bot.</p>"
        f"{failed}"
        "<script async src='https://telegram.org/js/telegram-widget.js?22' "
        f"data-telegram-login='{html.escape(name)}' data-size='large' "
        f"data-auth-url='{html.escape(auth_url)}'></script></div>",
    )


async def _logout(request: web.Request) -> web.Response:
    response = web.HTTPFound(request.app[HOME])
    response.del_cookie(SESSION_COOKIE, path=request.app[HOME])
    raise response


async def _home(request: web.Request) -> web.Response:
    home = request.app[HOME]
    data = _bot_data()
    uid = request[USER]
    is_admin = is_owner(uid) or uid in data.get("troubleshooter_admins", {})
    bot = turbine_troubleshooter.application
    name = bot.bot.username if bot is not None else ""
    bot_link = f"<a href='https://t.me/{quote(name)}'>@{html.escape(name)}</a>"
    wtgs = getattr(SETTINGS.content, "WTG_MAP", None) or {}
    nodes = (SETTINGS.menu or {}).get("nodes", [])
    top = sorted(
        (n for n in nodes if not n["parent_id"]), key=lambda n: n["title"].lower()
    )
    menu = "".join(
        f"<li><a href='{home}menu/{n['id']}'>{html.escape(n['title'])}</a></li>"
        for n in top
    )
    return _html(
        request,
        SETTINGS.name,
        f"<h1>{html.escape(SETTINGS.name)}</h1>"
        f"<form class='search' action='{home}codes'>"
        f"<input type='search' name='q' placeholder='Search "
        f"{len(data.get('codes', {}))} fault codes' required>"
        "<button type='submit'>Search</button></form>"
        f"<form class='search' action='{home}parts'>"
        f"<input type='search' name='q' placeholder='Search "
        f"{len(data.get('parts', []))} spare parts' required>"
        "<button type='submit'>Search</button></form>"
        + (
            f"<form class='search' action='{home}wtg'>"
            f"<input type='search' name='q' placeholder='Search {len(wtgs)} WTG "
            "serials' required><button type='submit'>Search</button></form>"
            if wtgs
            else ""
        )
        + (
            f"<ul class='list'><li><a href='{home}io'>🔌 IO Boards</a></li></ul>"
            if getattr(SETTINGS.content, "IO_BOARDS", None)
            else ""
        )
        + (f"<h2>Menus</h2><ul class='list'>{menu}</ul>" if menu else "")
        + "<h2>Adding and fixing things</h2><div class='card'>"
        + (
            "<p>This website is read-only. As an admin, you add and edit codes, "
            f"parts, menus, photos and PDFs from ⚙️ Admin Panel in {bot_link}. "
            "Changes show here straight away.</p>"
            if is_admin
            else "<p>This website is read-only. Spotted a mistake or something "
            f"missing? Tap 💬 Feedback in {bot_link} and an admin will sort it."
            "</p>"
        )
        + "</div>",
    )


async def _wtg(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    wtg, info = (
        find_wtg(text) if getattr(SETTINGS.content, "WTG_MAP", None) else (None, None)
    )
    found = (
        f"<div class='card'><b>WTG {html.escape(str(wtg))}</b><br>"
        f"Serial: <code>{html.escape(str(info['serial']))}</code><br>"
        f"IP: <code>{html.escape(str(info['ip']))}</code></div>"
        if info
        else f"<div class='card'>No WTG matches <code>{html.escape(text)}</code>.</div>"
    )
    return _html(
        request,
        f"WTG: {text}",
        f"<form class='search' action='{home}wtg'>"
        f"<input type='search' name='q' value='{html.escape(text)}' required>"
        f"<button type='submit'>Search</button></form>{found}",
    )


async def _io_boards(request: web.Request) -> web.Response:
    home = request.app[HOME]
    boards = getattr(SETTINGS.content, "IO_BOARDS", None) or {}
    items = "".join(
        f"<li><a href='{home}io/{quote(b)}'>{html.escape(boards[b]['name'])}</a></li>"
        for b in sorted(boards)
    )
    return _html(
        request,
        "IO Boards",
        f"<p class='crumbs'><a href='{home}'>Home</a></p><h1>IO Boards</h1>"
        f"<ul class='list'>{items}</ul>",
    )


async def _io_board(request: web.Request) -> web.Response:
    home = request.app[HOME]
    name = request.match_info["board"]
    entries = _bot_data().get("io_boards", {}).get(name)
    if entries is None:
        raise web.HTTPNotFound()
    board = (getattr(SETTINGS.content, "IO_BOARDS", None) or {}).get(
        name, {"name": name.upper(), "can": ""}
    )
    sections: dict[str, list[dict]] = {}
    for entry in entries:
        sections.setdefault(entry.get("section") or "General", []).append(entry)
    headed = any(entry.get("section") for entry in entries)
    tables = ""
    for section, rows in sorted(sections.items()):
        if headed:
            tables += f"<h2>{html.escape(section)}</h2>"
        tables += "<div class='card'><table><tr><th>Pin</th><th>Description</th></tr>"
        for entry in rows:
            description = str(entry.get("description") or "").strip()
            if description.lower() == "nan":
                description = ""
            tables += (
                f"<tr><td><code>{html.escape(str(entry.get('pin') or 'N/A'))}</code>"
                f"</td><td>{html.escape(description)}</td></tr>"
            )
        tables += "</table></div>"
    return _html(
        request,
        board["name"],
        f"<p class='crumbs'><a href='{home}'>Home</a> › "
        f"<a href='{home}io'>IO Boards</a></p><h1>{html.escape(board['name'])}</h1>"
        + (f"<p class='muted'>{html.escape(board['can'])}</p>" if board["can"] else "")
        + tables,
    )


async def _codes(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    codes = _bot_data().get("codes", {})
    match = codes.get(text)
    if match:
        raise web.HTTPFound(f"{home}codes/{match['id']}")
    results = find_codes(text, codes, limit=10)
    found = "".join(
        f"<li><a href='{home}codes/{c['id']}'>🔧 {html.escape(str(c['code']))}</a></li>"
        for c in results
    )
    return _html(
        request,
        f"Codes: {text}",
        f"<form class='search' action='{home}codes'>"
        f"<input type='search' name='q' value='{html.escape(text)}' required>"
        "<button type='submit'>Search</button></form>"
        + (
            f"<p>No exact match for <code>{html.escape(text)}</code>. "
            f"Did you mean one of these?</p><ul class='list'>{found}</ul>"
            if found
            else f"<div class='card'>No fault code matches "
            f"<code>{html.escape(text)}</code>.</div>"
        ),
    )


async def _code(request: web.Request) -> web.Response:
    match = next(
        (
            c
            for c in _bot_data().get("codes", {}).values()
            if str(c.get("id")) == request.match_info["id"]
        ),
        None,
    )
    if not match:
        raise web.HTTPNotFound()
    return _html(
        request,
        f"Fault code {match['code']}",
        f"<h1>Fault code <code>{html.escape(str(match['code']))}</code></h1>"
        f"<h2>Advice</h2><div class='card text'>{html.escape(match['advice'] or '')}"
        f"</div><h2>Parts</h2><div class='card text'>"
        f"{html.escape(match['parts'] or '')}</div>",
    )


async def _parts(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    results = find_parts(text, _bot_data().get("parts", []), limit=20)
    cards = []
    for p in results:
        lines = [
            f"{html.escape(SETTINGS.part_no_label)}: <code>"
            f"{html.escape(p['part_no'])}</code>"
        ]
        if p.get("stock_no"):
            lines.append(
                f"{html.escape(SETTINGS.stock_no_label)}: <code>"
                f"{html.escape(p['stock_no'])}</code>"
            )
        if p.get("location"):
            lines.append(
                f"{html.escape(SETTINGS.location_label)}: {html.escape(p['location'])}"
            )
        cards.append(
            f"<div class='card'><b>{html.escape(p['description'])}</b><br>"
            + "<br>".join(lines)
            + "</div>"
        )
    return _html(
        request,
        f"Parts: {text}",
        f"<form class='search' action='{home}parts'>"
        f"<input type='search' name='q' value='{html.escape(text)}' required>"
        "<button type='submit'>Search</button></form>"
        + (
            "".join(cards)
            or f"<div class='card'>No parts match <b>{html.escape(text)}</b>.</div>"
        ),
    )


async def _menu(request: web.Request) -> web.Response:
    home = request.app[HOME]
    menu = SETTINGS.menu or {"nodes": [], "attachments": []}
    nodes = {str(n["id"]): n for n in menu["nodes"]}
    node = nodes.get(request.match_info["id"])
    if node is None:
        raise web.HTTPNotFound()

    crumbs = [f"<a href='{home}'>Home</a>"]
    parent = nodes.get(str(node["parent_id"]))
    trail: list[dict] = []
    while parent is not None and len(trail) < 20:
        trail.append(parent)
        parent = nodes.get(str(parent["parent_id"]))
    crumbs += [
        f"<a href='{home}menu/{n['id']}'>{html.escape(n['title'])}</a>"
        for n in reversed(trail)
    ]
    body = (
        f"<p class='crumbs'>{' › '.join(crumbs)}</p>"
        f"<h1>{html.escape(node['title'])}</h1>"
    )

    if node["type"] == "submenu":
        children = sorted(
            (n for n in menu["nodes"] if n["parent_id"] == node["id"]),
            key=lambda n: (n["sort_order"], n["id"]),
        )
        body += (
            "<ul class='list'>"
            + "".join(
                f"<li><a href='{home}menu/{n['id']}'>{html.escape(n['title'])}</a></li>"
                for n in children
            )
            + "</ul>"
        )
        return _html(request, node["title"], body)

    if node.get("body"):
        body += f"<div class='card text'>{markdown(node['body'])}</div>"
    files = []
    for a in menu["attachments"]:
        if a["node_id"] != node["id"]:
            continue
        on_disk = SETTINGS.files_dir and a["path"]
        if not (on_disk and (Path(SETTINGS.files_dir) / a["path"]).is_file()):
            files.append("<p class='muted'>📄 This file isn't on the website yet.</p>")
        elif a["type"] == "photo":
            files.append(
                f"<a href='{home}files/{a['id']}'>"
                f"<img src='{home}files/{a['id']}' alt='' loading='lazy'></a>"
            )
        else:
            files.append(
                f"<a class='file' href='{home}files/{a['id']}'>📄 Open "
                f"{html.escape(Path(a['path']).name)}</a>"
            )
    if files:
        body += "<div class='card files'>" + "".join(files) + "</div>"
    return _html(request, node["title"], body)


async def _file(request: web.Request) -> web.FileResponse:
    attachment = next(
        (
            a
            for a in (SETTINGS.menu or {}).get("attachments", [])
            if str(a["id"]) == request.match_info["id"] and a["node_id"]
        ),
        None,
    )
    if not attachment or not attachment["path"] or not SETTINGS.files_dir:
        raise web.HTTPNotFound()
    base = Path(SETTINGS.files_dir).resolve()
    path = (base / attachment["path"]).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(
        path,
        headers={
            "Cache-Control": "private, max-age=3600",
            "Content-Disposition": f'inline; filename="{quote(path.name)}"',
        },
    )
