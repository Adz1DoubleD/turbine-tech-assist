"""Admin pages for fault codes and spare parts: add, edit and remove."""

import html
from collections.abc import Awaitable, Callable
from functools import wraps
from urllib.parse import quote

from aiohttp import web

from ..actions.codes import add_code, change_code, remove_code
from ..actions.parts import (
    OPTIONAL_FIELDS,
    PART_FIELDS,
    add_part,
    change_part,
    find_part,
    part_label,
    remove_part,
)
from .core import ACTOR, ADMIN, HOME, OWNER, bot_data, done, field, form, respond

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


@admins_only
async def code_new(request: web.Request) -> web.Response:
    """Add a fault code."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    code, advice, parts = (str(sent.get(k, "")) for k in ("code", "advice", "parts"))
    problem = ""
    if request.method == "POST":
        entry, status = await add_code(bot_data(), request[ACTOR], code, advice, parts)
        if entry:
            raise done(request, f"codes/{entry['id']}", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        "Add Fault Code",
        f"<h1>➕ Add Fault Code</h1>{problem}<div class='card'>"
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
        part, status = await add_part(bot_data(), request[ACTOR], **values)
        if part:
            raise done(request, f"parts?q={quote(part['part_no'])}", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        "Add Spare Part",
        f"<h1>➕ Add Spare Part</h1>{problem}<div class='card'>"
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
        "🗑 Remove</a></div></div>",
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
