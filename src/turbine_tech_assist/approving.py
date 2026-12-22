"""The pages for submissions: the Waiting for Approval cards admins decide on,
and Waiting for Approval, where a user sees what they've sent and what happened to
it."""

import html
from datetime import datetime
from typing import Any

from aiohttp import web

from .actions import approvals
from .actions.parts import PART_FIELDS, part_label
from .core import ACTOR, ADMIN, HOME, USER, done, form, respond
from .db import decisions_get
from .helpers import library_order
from .manage import WAITING_PAGE
from .pages import markdown
from .store import DATA

FIELD_NAMES = {
    "advice": "Advice",
    "parts": "Parts",
    "name": "Name",
    "title": "Title",
    "body": "Text",
    "parent_id": "Folder",
}


def field_name(name: str) -> str:
    """A field as people read it, such as "Text" for body."""
    if name in PART_FIELDS:
        return part_label(name)
    return FIELD_NAMES.get(name, name.replace("_", " ").capitalize())


def shown(name: str, value: Any) -> str:
    """A field's value as people read it: a folder by its place."""
    if name == "parent_id":
        return approvals.place(value) if value else "Homepage"
    return str(value or "None")


def file_link(request: web.Request, row: dict[str, Any]) -> str:
    return (
        f"<a class='file' href='{request.app[HOME]}files/{row['id']}'>"
        f"Open the {'PDF' if row['type'] == 'document' else 'photo'}</a>"
    )


def details(request: web.Request, submission: dict[str, Any]) -> str:
    """What a submission is, to check before deciding: a new entry's fields, a
    folder's contents, or an edit's old and new values."""
    kind, row, what = submission["kind"], submission["row"], submission["what"]
    if what == "edit":
        values = row["pending"]["values"]
        return "".join(
            f"<div class='diff'><b>{html.escape(field_name(f))}</b>"
            f"<div class='was'>{html.escape(shown(f, row.get(f)))}</div>"
            f"<div class='now'>{html.escape(shown(f, v))}</div></div>"
            for f, v in values.items()
            if shown(f, row.get(f)) != shown(f, v)
        )
    if kind == "code":
        return (
            f"<p><b>Advice</b></p>{markdown(row.get('advice') or 'None')}"
            f"<p><b>Parts</b></p>{markdown(row.get('parts') or 'None')}"
        )
    if kind == "part":
        return "".join(
            f"<p><b>{html.escape(part_label(f))}:</b> "
            f"{html.escape(str(row.get(f) or 'None'))}</p>"
            for f in PART_FIELDS
        )
    if kind == "task_list":
        return f"<p>{row['number']} {html.escape(row['name'])}</p>"
    if kind == "file":
        return file_link(request, row)
    lines = []
    for item in sorted(
        submission["rows"],
        key=lambda r: (
            [
                library_order(p)
                for p in approvals.place(
                    r["node_id"] if r["kind"] == "file" else r["id"], submission["by"]
                ).split(" › ")
            ]
            + ([(True, [chr(0x10FFFF)])] if r["kind"] == "file" else [])
        ),
    ):
        file = item["kind"] == "file"
        depth = (
            approvals.place(
                item["node_id"] if file else item["id"], submission["by"]
            ).count(" › ")
            - approvals.place(row["id"], submission["by"]).count(" › ")
            + file
        )
        if file:
            lines.append(
                "<li>"
                + file_link(request, item).replace(
                    "<a ", f"<a style='padding-left:{16 + depth * 16}px' ", 1
                )
                + "</li>"
            )
            continue
        lines.append(
            f"<li><div class='gone' style='padding-left:{16 + depth * 16}px'><div>"
            f"{'Folder' if item['type'] == 'folder' else 'Page'}: "
            f"{html.escape(item['title'])}"
            + (
                f"<div class='sub'>{markdown(item['body'])}</div>"
                if item.get("body")
                else ""
            )
            + "</div></div></li>"
        )
    return "<ul class='list'>" + "".join(lines) + "</ul>"


def title(submission: dict[str, Any]) -> str:
    """A submission's heading, such as "Edit: Fault code 1234", and for a
    folder how much is in it, such as "3 folders, 5 pages, 2 files"."""
    what = "New" if submission["what"] == "new" else "Edit"
    inside = [
        r
        for r in submission["rows"]
        if submission["kind"] == "library"
        and (r.get("kind") == "file" or r["id"] != submission["row"]["id"])
    ]
    counts = [
        (
            sum(r["kind"] == "library" and r["type"] == "folder" for r in inside),
            "folder",
        ),
        (sum(r["kind"] == "library" and r["type"] == "page" for r in inside), "page"),
        (sum(r["kind"] == "file" for r in inside), "file"),
    ]
    return (
        f"{what}: "
        + approvals.label(submission["kind"], submission["row"], submission["by"])
        + (
            " · " + ", ".join(f"{n} {w}{'s' if n != 1 else ''}" for n, w in counts if n)
            if inside
            else ""
        )
    )


def queue_cards(request: web.Request) -> str:
    """The Waiting for Approval section on the Admin page: one card per
    submission, oldest first, with Approve and Decline, except on your own."""
    home = request.app[HOME]
    cards = []
    for s in approvals.queue():
        own = s["by"] == request[USER]
        seen = approvals.stamp(s)
        buttons = (
            "<p class='muted'>Waiting for another admin.</p>"
            if own
            else "<div class='actions'>"
            + form(
                request,
                f"{home}approvals/approve",
                f"<input type='hidden' name='ref' value='{s['ref']}'>"
                f"<input type='hidden' name='seen' value='{seen}'>",
                "Approve",
            )
            + f"<a class='button quiet' href='{home}approvals/decline' "
            "data-ask='Decline it?' "
            "data-detail='They&#x27;re told, with your reason.' "
            "data-field='Why?' data-name='reason' data-max='300' "
            f"data-post-ref='{s['ref']}' data-post-seen='{seen}' "
            "data-yes='Decline'>Decline</a></div>"
        )
        cards.append(
            f"<div class='card' id='{html.escape(s['ref'])}'>"
            f"<b>{html.escape(title(s))}</b>"
            f"<p class='muted'>{html.escape(DATA.names.get(s['by']) or 'Someone')} · "
            f"{datetime.strptime(s['at'][:16], '%Y-%m-%d %H:%M'):%d %b %H:%M}</p>"
            + details(request, s)
            + buttons
            + "</div>"
        )
    if not cards:
        return ""
    return "<h2 id='approvals'>Waiting for Approval</h2>" + "".join(cards)


async def approve(request: web.Request) -> web.Response:
    """An admin approves a submission."""
    return await decide(request, True)


async def decline(request: web.Request) -> web.Response:
    """An admin declines a submission, with why."""
    return await decide(request, False)


async def decide(request: web.Request, yes: bool) -> web.Response:
    if not request[ADMIN]:
        raise web.HTTPForbidden(text="Only admins can do that.")
    sent = await request.post()
    message = await approvals.decide(
        request[ACTOR],
        str(sent.get("ref", "")),
        str(sent.get("seen", "")),
        yes,
        str(sent.get("reason", "")),
    )
    raise done(request, "admin#approvals", message)


async def withdraw(request: web.Request) -> web.Response:
    """The sender takes back something still waiting."""
    message = await approvals.withdraw(
        request[ACTOR], str((await request.post()).get("ref", ""))
    )
    raise done(request, WAITING_PAGE, message)


async def submissions(request: web.Request) -> web.Response:
    """Waiting for Approval: what you've sent that's still waiting, which you can
    change or take back, and what's been decided lately, with the reasons."""
    home = request.app[HOME]
    waiting = approvals.mine(request[USER])
    decided = await decisions_get(request[USER])
    body = "<h1>Waiting for Approval</h1>"
    if not waiting and not decided:
        body += (
            "<div class='card'>Nothing yet. Anything you add or edit is checked "
            "by an admin before it goes live.<div class='actions'>"
            f"<a class='button quiet' href='{home}add'>Add</a></div></div>"
        )
    if waiting:
        body += "".join(
            "<div class='card'>"
            f"<b>{html.escape(title(s))}</b>"
            "<p class='muted'>Sent "
            f"{datetime.strptime(s['at'][:16], '%Y-%m-%d %H:%M'):%d %b %H:%M}</p>"
            + details(request, s)
            + "<div class='actions'>"
            + (
                f"<a class='button quiet' href='{home}"
                + {
                    "code": f"codes/{s['row']['id']}",
                    "part": f"parts/{s['row']['id']}",
                    "task_list": f"task-lists/{s['row'].get('number')}",
                    "file": f"library/{s['row'].get('node_id')}",
                }.get(s["kind"], f"library/{s['row']['id']}")
                + "/edit'>Edit</a>"
                if s["what"] == "new"
                else ""
            )
            + (
                f"<a class='button quiet' href='{home}library/new?parent="
                f"{s['row']['id']}'>Add Inside</a>"
                if s["kind"] == "library" and s["row"]["type"] == "folder"
                else ""
            )
            + form(
                request,
                f"{home}approvals/withdraw",
                f"<input type='hidden' name='ref' value='{s['ref']}'>",
                "Withdraw",
            ).replace("<button type='submit'>", "<button type='submit' class='quiet'>")
            + "</div></div>"
            for s in waiting
        )
    if decided:
        body += (
            "<h2>Decided</h2><ul class='list'>"
            + "".join(
                "<li><span class='gone'>"
                f"<span>{html.escape(n['text'].split(chr(10))[0])}"
                f"<span class='sub'>{n['sent_at']:%d %b %H:%M}"
                + (
                    " · " + html.escape(n["text"].split("Why: ", 1)[1])
                    if "Why: " in n["text"]
                    else ""
                )
                + "</span></span></span></li>"
                for n in decided
            )
            + "</ul>"
        )
    return respond(request, "Waiting for Approval", body, back=("profile", "Profile"))
