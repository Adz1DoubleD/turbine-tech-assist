"""The read-only pages: searches, content and files."""

import html
import mimetypes
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

from aiohttp import web

from . import weather
from .approving import field_name, shown
from .core import (
    ADMIN,
    HOME,
    MOST,
    USER,
    remove_button,
    respond,
    show_all,
)
from .db import get_neighbours, stat_add
from .helpers import (
    find_codes,
    find_parts,
    find_task_lists,
    library_order,
    page_path,
)
from .icons import PATHS, SVG
from .pages import markdown
from .settings import SETTINGS
from .site_map import middle
from .storage import r2
from .store import DATA


def history(request: web.Request, kind: str, item: dict) -> str:
    """Who added something and the last few people who changed it, each name
    opening their page on People. Admins also get every edit, newest first,
    with Undo. People are kept as account numbers and named from the users
    list; names from before then, of people no longer on it, are kept as they
    were."""
    home = request.app[HOME]

    def who(person: Any) -> str:
        name = html.escape(str(DATA.names.get(person) or person))
        return (
            f"<a href='{home}users/{person}'>{name}</a>"
            if person in DATA.names
            else name
        )

    lines = []
    if item.get("added_by"):
        lines.append(f"Added by {who(item['added_by'])}")
    edits = item.get("edits") or []
    if edits:
        names = ", ".join(
            who(e.get("by")) + f" ({html.escape(str(e.get('at') or ''))})"
            for e in edits[-3:]
        )
        more = f" and {len(edits) - 3} more" if len(edits) > 3 else ""
        lines.append(f"Edited by {names}{more}")
    summary = f"<p class='muted history'>{'<br>'.join(lines)}</p>" if lines else ""
    if not request[ADMIN] or not edits:
        return summary
    key = item["number"] if kind == "task_list" else item["id"]
    here = request.path_qs.removeprefix(home)
    return (
        summary
        + f"<details class='card history'><summary>Edit history ({len(edits)})</summary>"
        + "".join(
            f"<div class='diff'><b>{who(e.get('by'))}</b> "
            f"<span class='muted'>{html.escape(str(e.get('at') or ''))}"
            + (" · an undo" if e.get("undo") else "")
            + "</span>"
            + "".join(
                f"<div><b>{html.escape(field_name(field))}</b>"
                f"<div class='was'>{html.escape(shown(field, old))}</div>"
                f"<div class='now'>{html.escape(shown(field, new))}</div></div>"
                for field, (old, new) in (e.get("changes") or {}).items()
            )
            + (
                ""
                if e.get("undo")
                else f"<a class='button quiet small' href='{home}undo/{kind}:{key}:{i}' "
                "data-ask='Undo this edit?' data-detail='This puts back what was "
                "there before. If it&#x27;s been changed again since, nothing is "
                f"undone.' data-post-next='{html.escape(here)}' data-yes='Undo'>"
                "Undo</a>"
            )
            + "</div>"
            for i, e in reversed(list(enumerate(edits)))
        )
        + "</details>"
    )


async def home(request: web.Request) -> web.Response:
    home = request.app[HOME]
    wtgs = DATA.turbines
    turbines = sum(not w[len(SETTINGS.wtg_prefix) :].startswith("OSS") for w in wtgs)
    task_lists = DATA.task_lists
    nodes = DATA.content
    top = sorted(
        (n for n in nodes if not n["parent_id"]),
        key=lambda n: library_order(n["title"]),
    )
    top_links = "".join(
        f"<li><a href='{home}{page_path('library', n)}'>"
        f"{html.escape(n['title'])}</a></li>"
        for n in top
    )
    return respond(
        request,
        SETTINGS.name,
        "<h1>What are you working on?</h1>"
        f"<form class='search' action='{home}search' role='search'>"
        + SVG.format(size=20, width=2, extra="", d=PATHS["search"])
        + "<input type='search' name='q' aria-label='Search codes, parts, task "
        "lists and the library' placeholder='Codes, parts, task lists, library…' "
        "required>"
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
                    f"{len(DATA.codes):,} code{'s' if len(DATA.codes) != 1 else ''}",
                    True,
                ),
                (
                    "parts",
                    "part",
                    "Spare Parts",
                    f"{len(DATA.parts):,} part{'s' if len(DATA.parts) != 1 else ''}",
                    True,
                ),
                (
                    "task-lists",
                    "list",
                    "Task Lists",
                    f"{len(task_lists):,} list{'s' if len(task_lists) != 1 else ''}",
                    bool(task_lists),
                ),
                ("wtg", "wtg", "Turbine Map", f"{turbines} WTGs", bool(wtgs)),
                (
                    "weather",
                    "weather",
                    "Weather",
                    "Wind and forecast",
                    weather.is_enabled(),
                ),
                (
                    "live-vessels",
                    "ship",
                    "Live Vessels",
                    "Ships around the farm",
                    middle() is not None,
                ),
            )
            if shown
        )
        + "</div>"
        + (
            "<h2 id='library'>Library</h2>"
            + (f"<ul class='list'>{top_links}</ul>" if top_links else "")
        )
        + f"<a class='button quiet people' href='{home}users'>"
        + SVG.format(size=20, width=2, extra="", d=PATHS["people"])
        + f"People · {len(DATA.approved)} technician"
        + ("s" if len(DATA.approved) != 1 else "")
        + "</a>",
    )


async def task_lists(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    every = DATA.task_lists
    numbers = find_task_lists(text) if text else sorted(every)
    items = "".join(
        f"<div class='row'><span><code>{n}</code> {html.escape(every[n])}</span>"
        f"<a class='button quiet small edit' href='{home}task-lists/{n}/edit'>Edit</a>"
        "</div>"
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
            f"<div class='card task-lists' id='task-lists'>{items}</div>"
            if items
            else f"<div class='card'>No task lists match <b>{html.escape(text)}</b>.</div>"
        )
        + "<div class='actions'>"
        + (
            "<button type='button' class='quiet' onclick=\"this.textContent="
            "document.getElementById('task-lists').classList.toggle('editing')"
            "?'Done':'Edit'\">Edit</button>"
            if items
            else f"<a class='button' href='{home}task-lists/new'>Add Task List</a>"
        )
        + "</div>",
        back=("", "Home"),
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
            f"'Search {len(codes):,} fault code{'s' if len(codes) != 1 else ''}' required autofocus>"
            "<button type='submit'>Search</button></form>",
            back=("", "Home"),
        )
    match = codes.get(text)
    results = [match] if match else find_codes(text, codes, limit=10)
    await stat_add("search", " ".join(text.lower().split()), len(results))
    if match:
        raise web.HTTPFound(home + page_path("codes", match))
    found = "".join(
        f"<li><a href='{home}{page_path('codes', c)}'>"
        f"{html.escape(str(c['code']))}</a></li>"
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
            f"<a class='button' href='{home}codes/new?code={quote(text)}'>"
            f"Add {html.escape(text)} as a new code</a>"
            if text not in codes
            else ""
        ),
        back=("codes", "Fault Codes"),
    )


async def code(request: web.Request) -> web.Response:
    home = request.app[HOME]
    wanted = request.match_info["id"]
    match = DATA.codes.get(wanted)
    if match is None:
        raise web.HTTPNotFound()
    await stat_add("code", str(match["id"]))
    before, after = await get_neighbours(int(match["id"]), "codes", order_by="code")
    by_id = {c["id"]: c for c in DATA.codes.values()}
    before = before if before in by_id else None
    after = after if after in by_id else None
    return respond(
        request,
        f"Fault code {match['code']}",
        f"<h1>Fault code <code>{html.escape(str(match['code']))}</code></h1>"
        + (
            "<div class='card'>"
            + "".join(
                f"<div class='text'>{label}{html.escape(text.strip())}</div>"
                for label, text in (
                    ("<b>Advice</b>\n", match["advice"] or ""),
                    ("<b>Parts</b>\n", match["parts"] or ""),
                )
                if text.strip()
            )
            + "</div>"
            if (match["advice"] or "").strip() or (match["parts"] or "").strip()
            else ""
        )
        + history(request, "code", match)
        + (
            "<div class='card note'>⏳ A change to this is waiting for approval.</div>"
            if match.get("pending")
            else ""
        )
        + (
            ""
            if match.get("pending") and not request[ADMIN]
            else "<div class='actions'>"
            f"<a class='button quiet' href='{home}codes/{match['id']}/edit'>Edit</a>"
            + remove_button(
                request,
                f"codes/{match['id']}/remove",
                f"fault code {match['code']}",
            )
            + "</div>"
        )
        + "<div class='actions'>"
        + (
            f"<a class='button quiet' href='{home}{page_path('codes', by_id[before])}'>"
            + SVG.format(size=18, width=2.2, extra="", d=PATHS["prev"])
            + "Prev</a>"
            if before
            else ""
        )
        + (
            f"<a class='button quiet' href='{home}{page_path('codes', by_id[after])}'>Next"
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
            f"{len(DATA.parts):,} spare part{'s' if len(DATA.parts) != 1 else ''}' required autofocus>"
            "<button type='submit'>Search</button></form>",
            back=("", "Home"),
        )
    results = find_parts(text, DATA.parts, limit=MOST + 1)
    await stat_add("search", " ".join(text.lower().split()), len(results))
    shown = MOST if "all" in request.query else 20
    cards = []
    for p in results[:shown]:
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
            + history(request, "part", p)
            + (
                "<div class='card note'>⏳ A change to this is waiting for approval."
                "</div>"
                if p.get("pending")
                else ""
            )
            + (
                ""
                if p.get("pending") and not request[ADMIN]
                else f"<div><a class='button quiet' href='{home}parts/{p['id']}/edit'>"
                "Edit</a></div>"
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
            f"<p class='muted'>{f'{MOST}+' if len(results) > MOST else len(results)} "
            f"{'spare part matches' if len(results) == 1 else 'spare parts match'} "
            f"<b>{html.escape(text)}</b>"
            + (f" · showing the first {shown}" if len(results) > shown else "")
            + "</p>"
            if results
            else ""
        )
        + (
            "".join(cards)
            or f"<div class='card'>No parts match <b>{html.escape(text)}</b>.</div>"
        )
        + show_all(
            f"{home}parts?q={quote(text)}&amp;all", len(results), shown, "Spare Parts"
        )
        + (
            ""
            if cards
            else f"<a class='button' href='{home}parts/new?part_no={quote(text)}'>"
            "Add Spare Part</a>"
        ),
        back=("parts", "Spare Parts"),
    )


async def content_page(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if not request.match_info.get("id", "").strip("/"):
        raise web.HTTPFound(home + "#library")
    nodes = {str(n["id"]): n for n in DATA.content}
    node = next(
        (
            n
            for n in DATA.content
            if page_path("library", n) == f"library/{request.match_info['id']}"
        ),
        None,
    )
    if node is None:
        raise web.HTTPNotFound()

    await stat_add("library", str(node["id"]))
    parent = nodes.get(str(node["parent_id"]))
    back = (
        (page_path("library", parent), parent["title"])
        if parent
        else ("#library", "Library")
    )
    body = f"<h1>{html.escape(node['title'])}</h1>"
    admin = (
        "<div class='card note'>⏳ A change to this is waiting for approval.</div>"
        if node.get("pending")
        else ""
    )
    if request[ADMIN] or not node.get("pending"):
        admin += (
            "<div class='actions'>"
            f"<a class='button quiet' href='{home}library/{node['id']}/edit'>Edit</a>"
            f"<a class='button quiet' href='{home}library/{node['id']}/move'>Move</a>"
            + remove_button(
                request, f"library/{node['id']}/remove", f'"{node["title"]}"'
            )
            + "</div>"
        )

    if node["type"] == "folder":
        children = sorted(
            (n for n in DATA.content if n["parent_id"] == node["id"]),
            key=lambda n: library_order(n["title"]),
        )
        body += (
            "<ul class='list'>"
            + "".join(
                f"<li><a href='{home}{page_path('library', n)}'>"
                f"{html.escape(n['title'])}</a></li>"
                for n in children
            )
            + "</ul>"
            if children
            else "<div class='card'>Nothing in this folder yet.</div>"
        )
        return respond(
            request,
            node["title"],
            body + history(request, "library", node) + admin,
            back=back,
        )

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
            files.append("<p class='muted'>This file isn't on the website yet.</p>")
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
    return respond(
        request,
        node["title"],
        body + history(request, "library", node) + admin,
        back=back,
    )


async def file(request: web.Request) -> web.StreamResponse:
    """A page's photo or PDF. A waiting one opens only for its sender and
    admins."""
    attachment = next(
        (
            a
            for a in [
                *DATA.attachments,
                *(
                    w
                    for w in DATA.waiting
                    if w["kind"] == "file"
                    and (request[ADMIN] or w["added_by"] == request[USER])
                ),
            ]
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
