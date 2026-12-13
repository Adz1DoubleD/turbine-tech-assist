"""Everything one person has added, edited and deleted, by type: their own from
their Profile, and anyone's for admins from the Users page."""

import html
from datetime import datetime
from urllib.parse import quote

from aiohttp import web

from ..actions.users import contributions as users_contributions
from ..db import deletes_get
from ..helpers import page_path
from ..store import DATA
from .core import ADMIN, HOME, USER, respond


async def contributions(request: web.Request) -> web.Response:
    """The codes, parts, Library pages and vessels the person added or edited,
    the most recent first, each linking to it, and what they deleted. Admins can
    see anyone's, from the Users page."""
    home = request.app[HOME]
    who = int(request.match_info.get("id") or request[USER])
    if who != request[USER] and not request[ADMIN]:
        raise web.HTTPForbidden(text="Only admins can see that.")
    name = DATA.names.get(who) or str(who)
    rows = [
        (
            c["kind"],
            max(
                [str(e.get("at") or "") for e in c["edits"]]
                + [
                    f"{i['added_at']:%Y-%m-%d %H:%M}"
                    if c["added"] and i.get("added_at")
                    else ""
                ]
            ),
            f"<li><a href='{home}{link}'><span>{html.escape(label)}"
            "<span class='sub'>"
            + " · ".join(
                (
                    [
                        "Added"
                        + (f" {i['added_at']:%d %b %Y}" if i.get("added_at") else "")
                    ]
                    if c["added"]
                    else []
                )
                + (
                    [
                        f"Edited {len(c['edits'])} "
                        f"time{'' if len(c['edits']) == 1 else 's'}, last "
                        + f"{datetime.strptime(last, '%Y-%m-%d %H:%M'):%d %b %Y}"
                    ]
                    if c["edits"]
                    else []
                )
            )
            + "</span></span></a></li>",
        )
        for c in users_contributions().get(who, [])
        for i in [c["item"]]
        for last in [str(c["edits"][-1].get("at")) if c["edits"] else ""]
        for label, link in [
            (str(i.get("code")), page_path("codes", i))
            if c["kind"] == "Fault code"
            else (
                f"{i.get('part_no')} {i.get('description')}",
                f"parts?q={quote(str(i.get('part_no')))}",
            )
            if c["kind"] == "Spare part"
            else (str(i.get("title")), page_path("library", i))
            if c["kind"] == "Library"
            else (str(i.get("name")), page_path("vessels", i))
        ]
    ] + [
        (
            "Deleted",
            f"{d['sent_at']:%Y-%m-%d %H:%M}",
            "<li><span class='gone'><span>"
            + html.escape(str(d["text"]).split("\n")[0].replace(" deleted: ", " "))
            + f"<span class='sub'>Deleted {d['sent_at']:%d %b %Y}</span>"
            "</span></span></li>",
        )
        for d in await deletes_get(who)
    ]
    rows.sort(key=lambda r: r[1], reverse=True)
    title = "Your contributions" if who == request[USER] else f"{name}'s contributions"
    sections = [
        (heading, heading.lower().replace(" ", "-"), group)
        for kind, heading in (
            ("Fault code", "Fault codes"),
            ("Spare part", "Spare parts"),
            ("Library", "Library"),
            ("Vessel", "Vessels"),
            ("Deleted", "Deleted"),
        )
        for group in [[row for k, _, row in rows if k == kind]]
        if group
    ]
    return respond(
        request,
        title,
        f"<h1>{html.escape(title)}</h1>"
        + (
            "<nav class='chips' aria-label='Sections'>"
            + "".join(
                f"<a class='chip' href='#{key}'>{heading} ({len(group)})</a>"
                for heading, key, group in sections
            )
            + "</nav>"
            if len(sections) > 1
            else ""
        )
        + "".join(
            f"<h2 id='{key}'>{heading} ({len(group)})</h2><ul class='list'>"
            + "".join(group)
            + "</ul>"
            for heading, key, group in sections
        )
        + (
            ""
            if rows
            else "<div class='card'>Nothing added, edited or deleted yet.</div>"
        ),
        back=("profile", "Profile") if who == request[USER] else (f"users/{who}", name),
    )
