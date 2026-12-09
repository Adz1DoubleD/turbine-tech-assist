"""The read-only pages: searches, content, files, IO boards and the weather."""

import base64
import html
from pathlib import Path
from urllib.parse import quote

from aiohttp import web

from .. import weather
from ..actions.content import pending_files
from ..actions.users import pending_requests
from ..db import get_neighbours
from ..helpers import find_codes, find_parts, find_task_lists, find_wtg
from ..settings import SETTINGS
from .core import ADMIN, HOME, OWNER, bot_data, respond
from .pages import markdown

ADMIN_LINKS = [
    ("codes/new", "➕ Add Fault Code"),
    ("parts/new", "➕ Add Spare Part"),
    ("users", "👥 Users"),
    ("export", "📤 Export"),
]
USER_LINKS = [
    ("feedback", "💬 Feedback"),
    ("settings", "👤 Settings"),
]


def history(item: dict) -> str:
    """Who added something and the last few people who changed it."""
    lines = []
    if item.get("added_by"):
        lines.append(f"Added by {html.escape(str(item['added_by']))}")
    edits = item.get("edits") or []
    if edits:
        names = ", ".join(
            f"{html.escape(str(e.get('by')))} ({html.escape(str(e.get('at') or ''))})"
            for e in edits[-3:]
        )
        more = f" and {len(edits) - 3} more" if len(edits) > 3 else ""
        lines.append(f"Edited by {names}{more}")
    return f"<p class='muted'>{'<br>'.join(lines)}</p>" if lines else ""


async def home(request: web.Request) -> web.Response:
    home = request.app[HOME]
    data = bot_data()
    waiting = len(pending_requests(data)) + len(data.get("pending_delete_requests", {}))
    wtgs = getattr(SETTINGS.content, "WTG_MAP", None) or {}
    task_lists = getattr(SETTINGS.content, "TASK_LISTS", None) or {}
    nodes = (SETTINGS.content_items or {}).get("nodes", [])
    top = sorted(
        (n for n in nodes if not n["parent_id"]), key=lambda n: n["title"].lower()
    )
    top_links = "".join(
        f"<li><a href='{home}content/{n['id']}'>{html.escape(n['title'])}</a></li>"
        for n in top
    )
    return respond(
        request,
        SETTINGS.name,
        f"<h1>{html.escape(SETTINGS.name)}</h1>"
        f"<form class='search' action='{home}codes'>"
        f"<input type='search' name='q' placeholder='🔍 Search "
        f"{len(data.get('codes', {}))} Fault Codes' required>"
        "<button type='submit'>Search</button></form>"
        f"<form class='search' action='{home}parts'>"
        f"<input type='search' name='q' placeholder='🔍 Search "
        f"{len(data.get('parts', []))} Spare Parts' required>"
        "<button type='submit'>Search</button></form>"
        + (
            f"<form class='search' action='{home}wtg'>"
            f"<input type='search' name='q' placeholder='🔍 Search {len(wtgs)} WTG "
            "Serials' required><button type='submit'>Search</button></form>"
            if wtgs
            else ""
        )
        + "<ul class='list'>"
        + (
            f"<li><a href='{home}io'>🔌 View IO Boards</a></li>"
            if getattr(SETTINGS.content, "IO_BOARDS", None)
            else ""
        )
        + (
            f"<li><a href='{home}task-lists'>🧰 View Task Lists</a></li>"
            if task_lists
            else ""
        )
        + (
            f"<li><a href='{home}weather'>🌦 View Weather</a></li>"
            if weather.is_enabled()
            else ""
        )
        + "</ul>"
        + (f"<h2>📚 Content</h2><ul class='list'>{top_links}</ul>" if top_links else "")
        + (
            f"<a class='button quiet' href='{home}content/new?parent=0'>➕ Add Content</a>"
            if request[ADMIN]
            else ""
        )
        + (
            "<h2>⚙️ Admin Panel</h2><ul class='list'>"
            + (
                f"<li><a href='{home}requests'>📥 Requests ({waiting})</a></li>"
                f"<li><a href='{home}pending-files'>📎 Pending files "
                f"({len(pending_files())})</a></li>"
                f"<li><a href='{home}import'>📥 Import</a></li>"
                f"<li><a href='{home}broadcast'>📢 Broadcast</a></li>"
                f"<li><a href='{home}notify-users'>🔔 Notify Users</a></li>"
                if request[OWNER]
                else ""
            )
            + "".join(
                f"<li><a href='{home}{path}'>{label}</a></li>"
                for path, label in ADMIN_LINKS
            )
            + "</ul>"
            if request[ADMIN]
            else ""
        )
        + "<h2>👤 User Panel</h2><ul class='list'>"
        + "".join(
            f"<li><a href='{home}{path}'>{label}</a></li>" for path, label in USER_LINKS
        )
        + "</ul>",
    )


async def wtg(request: web.Request) -> web.Response:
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
    return respond(
        request,
        f"WTG: {text}",
        f"<form class='search' action='{home}wtg'>"
        f"<input type='search' name='q' value='{html.escape(text)}' required>"
        f"<button type='submit'>Search</button></form>{found}",
    )


async def task_lists(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    every = getattr(SETTINGS.content, "TASK_LISTS", None) or {}
    numbers = find_task_lists(text) if text else sorted(every)
    items = "<br>".join(
        f"<code>{n}</code> {html.escape(every[n])}"
        + (
            f" <a href='{home}task-lists/{n}/remove' title='Delete task list {n}'>🗑</a>"
            if request[ADMIN]
            else ""
        )
        for n in numbers
    )
    return respond(
        request,
        f"Task Lists: {text}" if text else "Task Lists",
        f"<p class='crumbs'><a href='{home}'>Home</a></p><h1>🧰 Task Lists</h1>"
        f"<form class='search' action='{home}task-lists'>"
        f"<input type='search' name='q' value='{html.escape(text)}' "
        "placeholder='Task list number or name'><button type='submit'>Search</button></form>"
        + (
            f"<div class='card'>{items}</div>"
            if items
            else f"<div class='card'>No task lists match <b>{html.escape(text)}</b>.</div>"
        )
        + (
            f"<a class='button quiet' href='{home}task-lists/new'>➕ Add Task List</a>"
            if request[ADMIN]
            else ""
        ),
    )


async def io_boards(request: web.Request) -> web.Response:
    home = request.app[HOME]
    boards = getattr(SETTINGS.content, "IO_BOARDS", None) or {}
    items = "".join(
        f"<li><a href='{home}io/{quote(b)}'>{html.escape(boards[b]['name'])}</a></li>"
        for b in sorted(boards)
    )
    return respond(
        request,
        "IO Boards",
        f"<p class='crumbs'><a href='{home}'>Home</a></p><h1>IO Boards</h1>"
        f"<ul class='list'>{items}</ul>",
    )


async def io_board(request: web.Request) -> web.Response:
    home = request.app[HOME]
    name = request.match_info["board"]
    entries = bot_data().get("io_boards", {}).get(name)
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
    return respond(
        request,
        board["name"],
        f"<p class='crumbs'><a href='{home}'>Home</a> › "
        f"<a href='{home}io'>IO Boards</a></p><h1>{html.escape(board['name'])}</h1>"
        + (f"<p class='muted'>{html.escape(board['can'])}</p>" if board["can"] else "")
        + tables,
    )


async def codes(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    codes = bot_data().get("codes", {})
    match = codes.get(text)
    if match:
        raise web.HTTPFound(f"{home}codes/{match['id']}")
    results = find_codes(text, codes, limit=10)
    found = "".join(
        f"<li><a href='{home}codes/{c['id']}'>🔧 {html.escape(str(c['code']))}</a></li>"
        for c in results
    )
    return respond(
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
        )
        + (
            f"<a class='button quiet' href='{home}codes/new?code={quote(text)}'>"
            f"➕ Add {html.escape(text)} as a new code</a>"
            if request[ADMIN] and text not in codes
            else ""
        ),
    )


async def code(request: web.Request) -> web.Response:
    home = request.app[HOME]
    match = next(
        (
            c
            for c in bot_data().get("codes", {}).values()
            if str(c.get("id")) == request.match_info["id"]
        ),
        None,
    )
    if not match:
        raise web.HTTPNotFound()
    before, after = await get_neighbours(int(match["id"]), "codes", order_by="code")
    return respond(
        request,
        f"Fault code {match['code']}",
        f"<h1>Fault code <code>{html.escape(str(match['code']))}</code></h1>"
        f"<h2>Advice</h2><div class='card text'>{html.escape(match['advice'] or '')}"
        f"</div><h2>Parts</h2><div class='card text'>"
        f"{html.escape(match['parts'] or '')}</div>"
        + history(match)
        + (
            "<div class='actions'>"
            f"<a class='button' href='{home}codes/{match['id']}/edit'>✏️ Edit</a>"
            f"<a class='button quiet danger' href='{home}codes/{match['id']}/remove'>"
            "🗑 Remove</a></div>"
            if request[ADMIN]
            else ""
        )
        + "<div class='actions'>"
        + (
            f"<a class='button quiet' href='{home}codes/{before}'>⬅️ Prev</a>"
            if before
            else ""
        )
        + (
            f"<a class='button quiet' href='{home}codes/{after}'>Next ➡️</a>"
            if after
            else ""
        )
        + "</div>",
    )


async def parts(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    results = find_parts(text, bot_data().get("parts", []), limit=20)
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
            + (
                f"<br><a class='button quiet' href='{home}parts/{p['id']}/edit'>"
                "✏️ Edit</a>"
                if request[ADMIN]
                else ""
            )
            + "</div>"
        )
    return respond(
        request,
        f"Parts: {text}",
        f"<form class='search' action='{home}parts'>"
        f"<input type='search' name='q' value='{html.escape(text)}' required>"
        "<button type='submit'>Search</button></form>"
        + (
            "".join(cards)
            or f"<div class='card'>No parts match <b>{html.escape(text)}</b>.</div>"
        )
        + (
            f"<a class='button quiet' href='{home}parts/new'>➕ Add Spare Part</a>"
            if request[ADMIN]
            else ""
        ),
    )


async def content_page(request: web.Request) -> web.Response:
    home = request.app[HOME]
    tree = SETTINGS.content_items or {"nodes": [], "attachments": []}
    nodes = {str(n["id"]): n for n in tree["nodes"]}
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
        f"<a href='{home}content/{n['id']}'>{html.escape(n['title'])}</a>"
        for n in reversed(trail)
    ]
    body = (
        f"<p class='crumbs'>{' › '.join(crumbs)}</p>"
        f"<h1>{html.escape(node['title'])}</h1>"
    )
    admin = (
        "<div class='actions'>"
        + (
            f"<a class='button' href='{home}content/new?parent={node['id']}'>➕ Add here</a>"
            if node["type"] == "folder"
            else ""
        )
        + f"<a class='button quiet' href='{home}content/{node['id']}/edit'>✏️ Edit</a>"
        f"<a class='button quiet danger' href='{home}content/{node['id']}/remove'>"
        "🗑 Delete</a></div>"
        if request[ADMIN]
        else ""
    )

    if node["type"] == "folder":
        children = sorted(
            (n for n in tree["nodes"] if n["parent_id"] == node["id"]),
            key=lambda n: (n["sort_order"], n["id"]),
        )
        body += (
            "<ul class='list'>"
            + "".join(
                f"<li><a href='{home}content/{n['id']}'>{html.escape(n['title'])}</a></li>"
                for n in children
            )
            + "</ul>"
        )
        return respond(request, node["title"], body + admin)

    if node.get("body"):
        body += f"<div class='card text'>{markdown(node['body'])}</div>"
    files = []
    for a in tree["attachments"]:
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
    return respond(request, node["title"], body + admin)


async def file(request: web.Request) -> web.FileResponse:
    attachment = next(
        (
            a
            for a in (SETTINGS.content_items or {}).get("attachments", [])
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


async def forecast(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if not weather.is_enabled():
        raise web.HTTPNotFound()
    tomorrow = request.query.get("day") == "tomorrow"
    block = await weather.weather_block(is_tomorrow=tomorrow, back=None)
    chart = ""
    if block.get("image"):
        picture = base64.b64encode(block["image"].getvalue()).decode()
        chart = f"<img src='data:image/png;base64,{picture}' alt='Sea state chart'>"
    return respond(
        request,
        "Weather",
        f"<p class='crumbs'><a href='{home}'>Home</a></p>"
        f"<h1>Weather {'tomorrow' if tomorrow else 'today'}</h1>"
        f"<div class='card text'>{markdown(block['text'])}</div>"
        + (f"<div class='card'>{chart}</div>" if chart else "")
        + (
            f"<a class='button' href='{home}weather'>☀️ View Today</a>"
            if tomorrow
            else f"<a class='button' href='{home}weather?day=tomorrow'>"
            "📅 View Tomorrow</a>"
        )
        + (
            "<a class='button quiet' href='"
            + html.escape(weather.CEFAS_PAGE_URL.format(buoy=SETTINGS.cefas_buoy))
            + "' rel='noopener noreferrer'>🌍 Cefas Wavenet</a>"
            if SETTINGS.cefas_buoy
            else ""
        ),
    )
