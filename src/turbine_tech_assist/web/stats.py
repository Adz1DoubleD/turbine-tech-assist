"""The admins' Stats page: what people search for, what they can't find, and
which pages they open most."""

import html
from urllib.parse import quote

from aiohttp import web

from ..db import stats_get
from ..helpers import page_path
from ..store import DATA
from .core import HOME, respond
from .manage import admins_only


@admins_only
async def stats(request: web.Request) -> web.Response:
    home = request.app[HOME]
    codes = {str(c["id"]): str(c["code"]) for c in DATA.codes.values()}
    by_id = {str(c["id"]): c for c in DATA.codes.values()}
    pages = {str(n["id"]): n["title"] for n in DATA.content}
    nodes = {str(n["id"]): n for n in DATA.content}
    sections: list[tuple[str, str, tuple[str, ...], list[tuple[str, str, tuple]]]] = [
        (
            "Searched, nothing found",
            "What people looked for and didn't find the last time they searched. "
            "Worth adding?",
            ("Search", "Times", "Last"),
            [
                (
                    f"search?q={quote(r['name'])}",
                    r["name"],
                    (str(r["hits"]), f"{r['last_at']:%d %b}"),
                )
                for r in await stats_get("search", found=False)
            ],
        ),
        (
            "Most searched",
            "",
            ("Search", "Times", "Results"),
            [
                (
                    f"search?q={quote(r['name'])}",
                    r["name"],
                    (str(r["hits"]), str(r["found"])),
                )
                for r in await stats_get("search", found=True)
            ],
        ),
        (
            "Most opened fault codes",
            "",
            ("Code", "Opens"),
            [
                (
                    page_path("codes", by_id[r["name"]]),
                    codes[r["name"]],
                    (str(r["hits"]),),
                )
                for r in await stats_get("code", limit=30)
                if r["name"] in codes
            ][:10],
        ),
        (
            "Most opened library pages",
            "",
            ("Page", "Opens"),
            [
                (
                    page_path("library", nodes[r["name"]]),
                    pages[r["name"]],
                    (str(r["hits"]),),
                )
                for r in await stats_get("library", limit=30)
                if r["name"] in pages
            ][:10],
        ),
    ]
    return respond(
        request,
        "Stats",
        "<h1>Stats</h1>"
        + "".join(
            f"<h2>{heading}</h2>"
            + (f"<p class='muted'>{note}</p>" if note else "")
            + (
                "<div class='card table'><table><tr>"
                + "".join(f"<th>{c}</th>" for c in columns)
                + "</tr>"
                + "".join(
                    f"<tr><td><a href='{home}{path}'>{html.escape(label)}</a></td>"
                    + "".join(f"<td>{c}</td>" for c in cells)
                    + "</tr>"
                    for path, label, cells in rows
                )
                + "</table></div>"
                if rows
                else "<div class='card muted'>Nothing yet.</div>"
            )
            for heading, note, columns, rows in sections
        ),
        back=("admin", "Admin"),
    )
