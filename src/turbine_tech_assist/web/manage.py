"""Admin pages for fault codes, spare parts and task lists: add, edit and remove."""

import html
from collections.abc import Awaitable, Callable
from functools import wraps
from urllib.parse import quote, urlencode

from aiohttp import web

from ..actions.codes import add_code, change_code, remove_code
from ..actions.parts import (
    OPTIONAL_FIELDS,
    PART_FIELDS,
    add_part,
    change_part,
    clean_part_value,
    find_part,
    part_label,
    remove_part,
)
from ..actions.task_lists import add_task_list, check_task_list, remove_task_list
from ..settings import SETTINGS
from .core import ACTOR, ADMIN, HOME, OWNER, bot_data, done, field, form, respond
from .pages import PATHS, SVG

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def admins_only(handler: Handler) -> Handler:
    """Turn away anyone who isn't an admin."""

    @wraps(handler)
    async def check(request: web.Request) -> web.StreamResponse:
        if not request[ADMIN]:
            raise web.HTTPForbidden(text="Only admins can do that.")
        return await handler(request)

    return check


def find_code(request: web.Request) -> dict:
    """The code named by the address, or a Not Found page."""
    code = next(
        (
            c
            for c in bot_data().get("codes", {}).values()
            if str(c.get("id")) == request.match_info["id"]
        ),
        None,
    )
    if code is None:
        raise web.HTTPNotFound()
    return code


def remove_page(
    request: web.Request, what: str, back: str, action: str
) -> web.Response:
    """Ask before removing something, saying whether the owner has to approve it."""
    home = request.app[HOME]
    owner = request[OWNER]
    return respond(
        request,
        "Remove?",
        f"<h1>Remove {html.escape(what)}?</h1><div class='card'>"
        + ("" if owner else "<p>The owner has to approve it before it's removed.</p>")
        + "<div class='actions'>"
        + form(
            request,
            f"{home}{action}",
            "",
            "Yes, Remove" if owner else "Yes, Ask the Owner",
        ).replace("<button type='submit'>", "<button type='submit' class='danger'>")
        + f"<a class='button quiet' href='{home}{back}'>Cancel</a></div></div>",
    )


def add_page(
    request: web.Request, what: str, action: str, values: dict[str, str]
) -> web.Response:
    """Ask before adding something, with what was typed kept for Cancel."""
    home = request.app[HOME]
    return respond(
        request,
        "Add?",
        f"<h1>Add {html.escape(what)}?</h1><div class='card'><div class='actions'>"
        + form(
            request,
            f"{home}{action}",
            "".join(
                f"<input type='hidden' name='{k}' value='{html.escape(v)}'>"
                for k, v in values.items()
            )
            + "<input type='hidden' name='confirm' value='1'>",
            "Yes, Add",
        )
        + f"<a class='button quiet' href='{home}{action}?{urlencode(values)}'>"
        "Cancel</a></div></div>",
    )


@admins_only
async def code_new(request: web.Request) -> web.Response:
    """Add a fault code."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    code, advice, parts = (str(sent.get(k, "")) for k in ("code", "advice", "parts"))
    problem = ""
    if request.method == "POST":
        new = code.strip() and code.strip() not in bot_data().get("codes", {})
        if new and not sent.get("confirm"):
            return add_page(
                request,
                f"fault code {code.strip()}",
                "codes/new",
                {"code": code, "advice": advice, "parts": parts},
            )
        entry, status = await add_code(bot_data(), request[ACTOR], code, advice, parts)
        if entry:
            raise done(request, f"codes/{entry['id']}", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        "Add Fault Code",
        f"<h1>Add Fault Code</h1>{problem}<div class='card'>"
        + form(
            request,
            f"{home}codes/new",
            field("Code", "code", code, required=True, maxlength=50)
            + field("Advice", "advice", advice, "textarea")
            + field("Parts", "parts", parts, "textarea"),
            "Add Fault Code",
        )
        + "</div>",
    )


@admins_only
async def code_edit(request: web.Request) -> web.Response:
    """Change a code's advice and parts."""
    home = request.app[HOME]
    code = find_code(request)
    if request.method == "POST":
        sent = await request.post()
        _, status = await change_code(
            bot_data(),
            request[ACTOR],
            code["code"],
            str(sent.get("advice", "")),
            str(sent.get("parts", "")),
        )
        raise done(request, f"codes/{code['id']}", status)
    return respond(
        request,
        f"Edit {code['code']}",
        f"<h1>Edit fault code <code>{html.escape(str(code['code']))}</code></h1>"
        "<div class='card'>"
        + form(
            request,
            f"{home}codes/{code['id']}/edit",
            field("Advice", "advice", code.get("advice") or "", "textarea")
            + field("Parts", "parts", code.get("parts") or "", "textarea"),
            "Save",
        )
        + f"<a class='button quiet' href='{home}codes/{code['id']}'>Cancel</a></div>",
    )


@admins_only
async def code_remove(request: web.Request) -> web.Response:
    """Remove a code, or ask the owner to."""
    code = find_code(request)
    if request.method == "POST":
        status = await remove_code(bot_data(), request[ACTOR], code["code"])
        raise done(request, "", status)
    return remove_page(
        request,
        f"fault code {code['code']}",
        f"codes/{code['id']}",
        f"codes/{code['id']}/remove",
    )


def part_fields(values: dict) -> str:
    """The four part fields, filled in with values."""
    return "".join(
        field(
            part_label(name) + (" (optional)" if name in OPTIONAL_FIELDS else ""),
            name,
            str(values.get(name) or ""),
            maxlength=limit,
            required=name not in OPTIONAL_FIELDS,
        )
        for name, (_, _, limit) in PART_FIELDS.items()
    )


@admins_only
async def part_new(request: web.Request) -> web.Response:
    """Add a spare part."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    values = {name: str(sent.get(name, "")) for name in PART_FIELDS}
    problem = ""
    if request.method == "POST":
        part_no = clean_part_value("part_no", values["part_no"])
        new = (
            part_no
            and clean_part_value("description", values["description"])
            and not any(p["part_no"] == part_no for p in bot_data().get("parts", []))
        )
        if new and not sent.get("confirm"):
            return add_page(
                request,
                f"{part_no} – {values['description'].strip()}",
                "parts/new",
                values,
            )
        part, status = await add_part(bot_data(), request[ACTOR], **values)
        if part:
            raise done(request, f"parts?q={quote(part['part_no'])}", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        "Add Spare Part",
        f"<h1>Add Spare Part</h1>{problem}<div class='card'>"
        + form(request, f"{home}parts/new", part_fields(values), "Add Part")
        + "</div>",
    )


@admins_only
async def part_edit(request: web.Request) -> web.Response:
    """Change a part's numbers, location or description."""
    home = request.app[HOME]
    part = find_part(bot_data(), request.match_info["id"])
    if part is None:
        raise web.HTTPNotFound()
    problem, values = "", dict(part)
    if request.method == "POST":
        sent = await request.post()
        values = {name: str(sent.get(name, "")) for name in PART_FIELDS}
        saved, status = await change_part(bot_data(), request[ACTOR], part, values)
        if saved or status.startswith("ℹ️"):
            raise done(request, f"parts/{part['id']}/edit", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        f"Edit {part['part_no']}",
        f"<h1>Edit part <code>{html.escape(part['part_no'])}</code></h1>{problem}"
        "<div class='card'>"
        + form(request, f"{home}parts/{part['id']}/edit", part_fields(values), "Save")
        + "<div class='actions'>"
        f"<a class='button quiet' href='{home}parts?q={quote(part['part_no'])}'>"
        "Back to the part</a>"
        f"<a class='button quiet danger' href='{home}parts/{part['id']}/remove'>"
        "Remove</a></div></div>",
    )


@admins_only
async def part_remove(request: web.Request) -> web.Response:
    """Remove a part, or ask the owner to."""
    part = find_part(bot_data(), request.match_info["id"])
    if part is None:
        raise web.HTTPNotFound()
    if request.method == "POST":
        status = await remove_part(bot_data(), request[ACTOR], part)
        raise done(request, "", status)
    return remove_page(
        request,
        f"{part['part_no']} – {part['description']}",
        f"parts/{part['id']}/edit",
        f"parts/{part['id']}/remove",
    )


@admins_only
async def add_entry(request: web.Request) -> web.Response:
    home = request.app[HOME]
    return respond(
        request,
        "Add Entry",
        f"<p class='crumbs'><a href='{home}'>Home</a></p><h1>Add Entry</h1>"
        "<p class='muted'>What are you adding?</p><div class='tiles'>"
        + "".join(
            f"<a href='{home}{href}'>"
            + SVG.format(size=24, width=1.8, extra="", d=PATHS[kind])
            + f"<div><b>{title}</b><br><span>{sub}</span></div></a>"
            for href, kind, title, sub in (
                ("codes/new", "code", "Fault Code", "Code, advice and parts"),
                (
                    "parts/new",
                    "part",
                    "Spare Part",
                    f"{SETTINGS.part_no_label} and stock",
                ),
                ("task-lists/new", "list", "Task List", "Number and name"),
                ("content/new?parent=0", "page", "Content", "A page or folder"),
            )
        )
        + "</div>",
    )


@admins_only
async def task_list_new(request: web.Request) -> web.Response:
    """Add a task list after "are you sure?". A number that's already used is refused."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    number, name = str(sent.get("number", "")), str(sent.get("name", ""))
    fields = field(
        "Task list number", "number", number, inputmode="numeric", required=True
    )
    fields += field("Name", "name", name, maxlength=160, required=True)
    problem = ""
    if request.method == "POST":
        checked, status = check_task_list(number, name)
        if checked is not None and sent.get("confirm"):
            added, status = await add_task_list(request[ACTOR], number, name)
            if added:
                raise done(request, "task-lists", status)
        elif checked is not None:
            return add_page(
                request,
                f"task list {checked} {status}",
                "task-lists/new",
                {"number": number, "name": name},
            )
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        "Add Task List",
        f"<h1>Add Task List</h1>{problem}<div class='card'>"
        + form(request, f"{home}task-lists/new", fields, "Add Task List")
        + "</div>",
    )


@admins_only
async def task_list_remove(request: web.Request) -> web.Response:
    """Remove a task list, or ask the owner to."""
    number = int(request.match_info["number"])
    name = SETTINGS.content.TASK_LISTS.get(number)
    if name is None:
        raise web.HTTPNotFound()
    if request.method == "POST":
        status = await remove_task_list(bot_data(), request[ACTOR], number)
        raise done(request, "task-lists", status)
    return remove_page(
        request,
        f"task list {number} {name}",
        "task-lists",
        f"task-lists/{number}/remove",
    )
