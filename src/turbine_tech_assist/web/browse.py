"""The read-only pages: searches, content, files and IO boards."""

import html
import mimetypes
import re
from pathlib import Path
from urllib.parse import quote

from aiohttp import web

from .. import weather
from ..db import get_neighbours
from ..helpers import find_codes, find_parts, find_task_lists
from ..news import LATEST, NEWS
from ..settings import SETTINGS
from ..storage import r2
from ..store import DATA
from .core import ADMIN, HOME, respond
from .pages import PATHS, SVG, markdown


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
    return f"<p class='muted history'>{'<br>'.join(lines)}</p>" if lines else ""


async def home(request: web.Request) -> web.Response:
    home = request.app[HOME]
    wtgs = DATA.turbines
    turbines = sum(not w[len(SETTINGS.wtg_prefix) :].startswith("OSS") for w in wtgs)
    task_lists = DATA.task_lists
    nodes = DATA.content
    top = sorted(
        (n for n in nodes if not n["parent_id"]), key=lambda n: n["title"].lower()
    )
    top_links = "".join(
        f"<li><a href='{home}library/{n['id']}'>{html.escape(n['title'])}</a></li>"
        for n in top
    )
    return respond(
        request,
        SETTINGS.name,
        f"<div id='news' class='card news' data-version='{LATEST}'>"
        "<button type='button' class='quiet close' aria-label='Close'>✕</button>"
        f"<b>What's new</b><ul>"
        + "".join(f"<li>{html.escape(line)}</li>" for line in NEWS[LATEST])
        + "</ul></div><script>(function(){var n=document.getElementById('news'),"
        "k='news-'+n.dataset.version;try{if(localStorage.getItem(k)){n.remove();"
        "return}}catch(e){}n.querySelector('.close').onclick=function(){"
        "try{localStorage.setItem(k,'1')}catch(e){}n.remove()}})()</script>"
        "<h1>What are you working on?</h1>"
        f"<form class='search' action='{home}search' role='search'>"
        + SVG.format(size=20, width=2, extra="", d=PATHS["search"])
        + "<input type='search' name='q' aria-label='Search codes, parts and Task "
        "Lists' placeholder='Codes, parts, Task Lists…' required>"
        "<button type='submit'>Search</button></form>"
        "<div class='tiles'>"
        + "".join(
            f"<a href='{home}{href}'>"
            + SVG.format(size=24, width=1.8, extra="", d=PATHS[kind])
            + f"<div><b>{title}</b><br><span>{sub}</span></div></a>"
            for href, kind, title, sub, shown in (
                (
                    "codes",
                    "code",
                    "Fault Codes",
                    f"{len(DATA.codes):,} codes",
                    True,
                ),
                (
                    "parts",
                    "part",
                    "Spare Parts",
                    f"{len(DATA.parts):,} parts",
                    True,
                ),
                (
                    "task-lists",
                    "list",
                    "Task Lists",
                    f"{len(task_lists)} lists",
                    bool(task_lists),
                ),
                (
                    "io",
                    "board",
                    "IO Boards",
                    f"{len(DATA.io_boards)} boards",
                    bool(DATA.io_boards),
                ),
                ("wtg", "wtg", "Turbine Map", f"{turbines} WTGs", bool(wtgs)),
                (
                    "weather",
                    "weather",
                    "Weather",
                    "Wind and forecast",
                    weather.is_enabled(),
                ),
            )
            if shown
        )
        + "</div>"
        + (
            "<h2 id='library'>Library</h2>"
            + (f"<ul class='list'>{top_links}</ul>" if top_links else "")
            + (
                f"<a class='button quiet' href='{home}library/new?parent=0'>"
                "Add to Library</a>"
                if request[ADMIN]
                else ""
            )
            if top_links or request[ADMIN]
            else ""
        )
        + (
            ""
            if request[ADMIN]
            else f"<ul class='list'><li><a href='{home}feedback'>Feedback</a></li></ul>"
        ),
    )


async def task_lists(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    every = DATA.task_lists
    numbers = find_task_lists(text) if text else sorted(every)
    items = "<br>".join(
        f"<code>{n}</code> {html.escape(every[n])}"
        + (
            f" · <a href='{home}task-lists/{n}/remove'>Remove</a>"
            if request[ADMIN]
            else ""
        )
        for n in numbers
    )
    return respond(
        request,
        f"Task Lists: {text}" if text else "Task Lists",
        "<h1>Task Lists</h1>"
        f"<form class='search' action='{home}task-lists'>"
        f"<input type='search' name='q' value='{html.escape(text)}' "
        "placeholder='Task list number or name'><button type='submit'>Search</button></form>"
        + (
            f"<div class='card'>{items}</div>"
            if items
            else f"<div class='card'>No task lists match <b>{html.escape(text)}</b>.</div>"
        )
        + (
            f"<a class='button quiet' href='{home}task-lists/new'>Add Task List</a>"
            if request[ADMIN]
            else ""
        ),
        back=("", "Home"),
    )


async def io_boards(request: web.Request) -> web.Response:
    home = request.app[HOME]
    boards = DATA.io_boards
    items = "".join(
        f"<li><a href='{home}io/{quote(b)}'>{html.escape(boards[b]['name'])}</a></li>"
        for b in sorted(boards)
    )
    return respond(
        request,
        "IO Boards",
        f"<h1>IO Boards</h1><ul class='list'>{items}</ul>",
        back=("", "Home"),
    )


async def io_board(request: web.Request) -> web.Response:
    name = request.match_info["board"]
    entries = DATA.io_pins.get(name)
    if entries is None:
        raise web.HTTPNotFound()
    board = (DATA.io_boards).get(name, {"name": name.upper(), "can": ""})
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
        f"<h1>{html.escape(board['name'])}</h1>"
        + (f"<p class='muted'>{html.escape(board['can'])}</p>" if board["can"] else "")
        + tables,
        back=("io", "IO Boards"),
    )


async def codes(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    codes = DATA.codes
    if not text:
        return respond(
            request,
            "Fault Codes",
            f"<h1>Fault Codes</h1><form class='search' action='{home}codes'>"
            f"<input type='search' name='q' aria-label='Fault code' placeholder="
            f"'Search {len(codes):,} Fault Codes' required autofocus>"
            "<button type='submit'>Search</button></form>"
            + (
                f"<a class='button quiet' href='{home}codes/new'>Add Fault Code</a>"
                if request[ADMIN]
                else ""
            ),
            back=("", "Home"),
        )
    match = codes.get(text)
    if match:
        raise web.HTTPFound(f"{home}codes/{match['id']}")
    results = find_codes(text, codes, limit=10)
    found = "".join(
        f"<li><a href='{home}codes/{c['id']}'>{html.escape(str(c['code']))}</a></li>"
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
            f"Add {html.escape(text)} as a new code</a>"
            if request[ADMIN] and text not in codes
            else ""
        ),
        back=("codes", "Fault Codes"),
    )


async def code(request: web.Request) -> web.Response:
    home = request.app[HOME]
    match = next(
        (
            c
            for c in DATA.codes.values()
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
            f"<a class='button' href='{home}codes/{match['id']}/edit'>Edit</a>"
            f"<a class='button quiet danger' href='{home}codes/{match['id']}/remove'>"
            "Remove</a></div>"
            if request[ADMIN]
            else ""
        )
        + "<div class='actions'>"
        + (
            f"<a class='button quiet' href='{home}codes/{before}'>"
            + SVG.format(size=18, width=2.2, extra="", d=PATHS["prev"])
            + "Prev</a>"
            if before
            else ""
        )
        + (
            f"<a class='button quiet' href='{home}codes/{after}'>Next"
            + SVG.format(size=18, width=2.2, extra="", d=PATHS["next"])
            + "</a>"
            if after
            else ""
        )
        + "</div>",
        back=("codes", "Fault Codes"),
    )


async def parts(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    if not text:
        return respond(
            request,
            "Spare Parts",
            f"<h1>Spare Parts</h1><form class='search' action='{home}parts'>"
            "<input type='search' name='q' aria-label='Part' placeholder='Search "
            f"{len(DATA.parts):,} Spare Parts' required autofocus>"
            "<button type='submit'>Search</button></form>"
            + (
                f"<a class='button quiet' href='{home}parts/new'>Add Spare Part</a>"
                if request[ADMIN]
                else ""
            ),
            back=("", "Home"),
        )
    results = find_parts(text, DATA.parts, limit=20)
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
            + history(p)
            + (
                f"<div><a class='button quiet' href='{home}parts/{p['id']}/edit'>"
                "Edit</a></div>"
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
            f"<a class='button quiet' href='{home}parts/new'>Add Spare Part</a>"
            if request[ADMIN]
            else ""
        ),
        back=("parts", "Spare Parts"),
    )


async def content_page(request: web.Request) -> web.Response:
    home = request.app[HOME]
    nodes = {str(n["id"]): n for n in DATA.content}
    node = nodes.get(request.match_info["id"])
    if node is None:
        raise web.HTTPNotFound()

    parent = nodes.get(str(node["parent_id"]))
    back = (
        (f"library/{parent['id']}", parent["title"])
        if parent
        else ("#library", "Library")
    )
    body = f"<h1>{html.escape(node['title'])}</h1>"
    admin = (
        "<div class='actions'>"
        + (
            f"<a class='button' href='{home}library/new?parent={node['id']}'>Add here</a>"
            if node["type"] == "folder"
            else ""
        )
        + f"<a class='button' href='{home}library/{node['id']}/edit'>Edit</a>"
        f"<a class='button quiet danger' href='{home}library/{node['id']}/remove'>"
        "Remove</a></div>"
        if request[ADMIN]
        else ""
    )

    if node["type"] == "folder":
        children = sorted(
            (n for n in DATA.content if n["parent_id"] == node["id"]),
            key=lambda n: [
                int(p) if p.isdigit() else p.lower()
                for p in re.split(r"(\d+)", n["title"])
            ],
        )
        body += (
            "<ul class='list'>"
            + "".join(
                f"<li><a href='{home}library/{n['id']}'>{html.escape(n['title'])}</a></li>"
                for n in children
            )
            + "</ul>"
        )
        return respond(request, node["title"], body + history(node) + admin, back=back)

    if (node.get("body") or "").strip():
        sections = []
        for block in re.split(r"\n\s*\n", node["body"].strip()):
            lines = [x.strip() for x in block.strip().splitlines()]
            heading = re.fullmatch(r"\*[^*]+\*", lines[0]) is not None
            rest = lines[1:] if heading else lines
            sections.append(
                "<section>"
                + (
                    f"<h{3 if rest else 2}>{markdown(lines[0])}</h{3 if rest else 2}>"
                    if heading
                    else ""
                )
                + (
                    "<ul>"
                    + "".join(f"<li>{markdown(x[2:])}</li>" for x in rest)
                    + "</ul>"
                    if rest and all(x.startswith("- ") for x in rest)
                    else f"<div class='text'>{markdown(chr(10).join(rest))}</div>"
                    if rest
                    else ""
                )
                + "</section>"
            )
        body += "<div class='card sheet'>" + "".join(sections) + "</div>"
    files = []
    for a in DATA.attachments:
        if a["node_id"] != node["id"]:
            continue
        on_disk = SETTINGS.files_dir and a["path"]
        in_r2 = SETTINGS.r2_bucket and a["path"] and a.get("status") == "saved"
        if not (
            in_r2 or (on_disk and (Path(SETTINGS.files_dir) / a["path"]).is_file())
        ):
            files.append("<p class='muted'>📄 This file isn't on the website yet.</p>")
        elif a["type"] == "photo":
            files.append(
                f"<a href='{home}files/{a['id']}'>"
                f"<img src='{home}files/{a['id']}' alt='' loading='lazy'></a>"
            )
        else:
            files.append(
                f"<a class='file' href='{home}files/{a['id']}'>Open "
                f"{html.escape(Path(a['path']).name)}</a>"
            )
    if files:
        body += "<div class='card files'>" + "".join(files) + "</div>"
    return respond(request, node["title"], body + history(node) + admin, back=back)


async def file(request: web.Request) -> web.StreamResponse:
    attachment = next(
        (
            a
            for a in DATA.attachments
            if str(a["id"]) == request.match_info["id"] and a["node_id"]
        ),
        None,
    )
    if not attachment or not attachment["path"] or ".." in attachment["path"]:
        raise web.HTTPNotFound()
    stored = await r2("GET", attachment["path"]) if SETTINGS.r2_bucket else None
    if stored is not None:
        return web.Response(
            body=stored,
            content_type=mimetypes.guess_type(attachment["path"])[0]
            or "application/octet-stream",
            headers={
                "Cache-Control": "private, max-age=3600",
                "Content-Disposition": "inline; filename="
                f'"{quote(Path(attachment["path"]).name)}"',
            },
        )
    if not SETTINGS.files_dir:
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
