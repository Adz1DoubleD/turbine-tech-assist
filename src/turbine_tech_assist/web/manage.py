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
from ..helpers import page_path
from ..settings import SETTINGS
from ..store import DATA
from .core import (
    ACTOR,
    ADMIN,
    HOME,
    OWNER,
    done,
    field,
    form,
    remove_button,
    respond,
)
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
            for c in DATA.codes.values()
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
        f"<h1>{'Remove' if owner else 'Ask to remove'} {html.escape(what)}?</h1>"
        "<div class='card'>"
        + ("" if owner else "<p>Once it's approved, it's removed everywhere.</p>")
        + "<div class='actions'>"
        + form(
            request,
            f"{home}{action}",
            "",
            "Yes, Remove" if owner else "Yes, Ask",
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
    """Add a fault code: first just the code, so one that's already there is found
    before anything else is typed, then its advice and parts."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    code, advice, parts = (str(sent.get(k, "")) for k in ("code", "advice", "parts"))
    code = " ".join(code.split())
    existing = next(
        (
            c
            for k, c in DATA.codes.items()
            if code and str(k).casefold() == code.casefold()
        ),
        None,
    )
    if not code:
        return respond(
            request,
            "Add Fault Code",
            "<h1>Add Fault Code</h1><div class='card'>"
            f"<form method='get' action='{home}codes/new'>"
            + field("Code", "code", "", required=True, maxlength=50, autofocus=True)
            + "<button type='submit'>Next</button></form></div>",
            back=("codes", "Fault Codes"),
        )
    if existing and request.method == "GET":
        name = html.escape(str(existing["code"]))
        return respond(
            request,
            "Add Fault Code",
            "<h1>Add Fault Code</h1>"
            f"<div class='card note'>Fault code <b>{name}</b> already exists.</div>"
            f"<a class='button' href='{home}{page_path('codes', existing)}'>Open {name}</a>"
            f"<a class='button quiet' href='{home}codes/{existing['id']}/edit'>"
            f"Edit {name}</a>"
            f"<a class='button quiet' href='{home}codes/new'>Add a Different Code</a>",
            back=("codes", "Fault Codes"),
        )
    problem = ""
    if request.method == "POST":
        new = not existing
        if new and not sent.get("confirm"):
            return add_page(
                request,
                f"fault code {code.strip()}",
                "codes/new",
                {"code": code, "advice": advice, "parts": parts},
            )
        entry, status = await add_code(request[ACTOR], code, advice, parts)
        if entry:
            raise done(request, page_path("codes", entry), status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        "Add Fault Code",
        f"<h1>Add Fault Code</h1>{problem}<div class='card'>"
        f"<p>Code: <b>{html.escape(code)}</b> · "
        f"<a href='{home}codes/new'>Change</a></p>"
        + form(
            request,
            f"{home}codes/new",
            f"<input type='hidden' name='code' value='{html.escape(code)}'>"
            + field("Advice", "advice", advice, "textarea")
            + field("Parts", "parts", parts, "textarea"),
            "Add Fault Code",
        )
        + "</div>",
        back=("codes", "Fault Codes"),
    )


@admins_only
async def code_edit(request: web.Request) -> web.Response:
    """Change a code's advice and parts."""
    home = request.app[HOME]
    code = find_code(request)
    if request.method == "POST":
        sent = await request.post()
        _, status = await change_code(
            request[ACTOR],
            code["code"],
            str(sent.get("advice", "")),
            str(sent.get("parts", "")),
        )
        raise done(
            request, page_path("codes", DATA.codes.get(code["code"], code)), status
        )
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
        + f"<a class='button quiet' href='{home}{page_path('codes', code)}'>Cancel</a>"
        "</div>",
        back=(page_path("codes", code), f"Fault code {code['code']}"),
    )


@admins_only
async def code_remove(request: web.Request) -> web.Response:
    """Remove a code, or ask the owner to."""
    code = find_code(request)
    if request.method == "POST":
        status = await remove_code(request[ACTOR], code["code"])
        raise done(request, "", status)
    return remove_page(
        request,
        f"fault code {code['code']}",
        page_path("codes", code),
        f"codes/{code['id']}/remove",
    )


def part_fields(values: dict, names: tuple[str, ...] = tuple(PART_FIELDS)) -> str:
    """The part fields (all four unless names says which), filled in with values."""
    return "".join(
        field(
            part_label(name) + (" (optional)" if name in OPTIONAL_FIELDS else ""),
            name,
            str(values.get(name) or ""),
            maxlength=limit,
            required=name not in OPTIONAL_FIELDS,
        )
        for name, (_, limit) in PART_FIELDS.items()
        if name in names
    )


@admins_only
async def part_new(request: web.Request) -> web.Response:
    """Add a spare part: first its two numbers, so a part that's already there is
    found before anything else is typed, then its description and location."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    values = {name: str(sent.get(name, "")) for name in PART_FIELDS}
    part_no = clean_part_value("part_no", values["part_no"])
    stock_no = clean_part_value("stock_no", values["stock_no"])
    parts = DATA.parts
    if not part_no:
        return respond(
            request,
            "Add Spare Part",
            "<h1>Add Spare Part</h1><div class='card'>"
            f"<form method='get' action='{home}parts/new'>"
            + part_fields(values, ("part_no", "stock_no"))
            + "<button type='submit'>Next</button></form></div>",
            back=("parts", "Spare Parts"),
        )
    if request.method == "GET":
        same_part = [p for p in parts if p["part_no"] == part_no]
        same_stock = [p for p in parts if stock_no and p.get("stock_no") == stock_no]
        clash = same_part or ([] if sent.get("anyway") else same_stock)
        if clash:
            label = part_label("part_no" if same_part else "stock_no")
            number = html.escape(part_no if same_part else stock_no)
            return respond(
                request,
                "Add Spare Part",
                "<h1>Add Spare Part</h1>"
                f"<div class='card note'>{html.escape(label)} <b>{number}</b> "
                + ("already exists." if same_part else "is already used by:")
                + "</div>"
                + "".join(
                    f"<div class='card'><b>{html.escape(p['part_no'])}</b> "
                    f"{html.escape(p.get('description') or '')}<br>"
                    f"<a class='button' href='{home}parts?q={quote(p['part_no'])}'>"
                    "Open</a>"
                    f"<a class='button quiet' href='{home}parts/{p['id']}/edit'>"
                    "Edit</a></div>"
                    for p in clash
                )
                + (
                    ""
                    if same_part
                    else f"<a class='button quiet' href='{home}parts/new?"
                    + urlencode(
                        {"part_no": part_no, "stock_no": stock_no, "anyway": "1"}
                    )
                    + "'>Add Anyway</a>"
                )
                + f"<a class='button quiet' href='{home}parts/new'>"
                "Add a different part</a>",
                back=("parts", "Spare Parts"),
            )
    problem = ""
    if request.method == "POST":
        new = clean_part_value("description", values["description"]) and not any(
            p["part_no"] == part_no for p in parts
        )
        if new and not sent.get("confirm"):
            return add_page(
                request,
                f"{part_no} – {values['description'].strip()}",
                "parts/new",
                values,
            )
        part, status = await add_part(request[ACTOR], **values)
        if part:
            raise done(request, f"parts?q={quote(part['part_no'])}", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        "Add Spare Part",
        f"<h1>Add Spare Part</h1>{problem}<div class='card'>"
        f"<p>{html.escape(part_label('part_no'))}: <b>{html.escape(part_no)}</b>"
        + (
            f" · {html.escape(part_label('stock_no'))}: <b>{html.escape(stock_no)}</b>"
            if stock_no
            else ""
        )
        + f" · <a href='{home}parts/new'>Change</a></p>"
        + form(
            request,
            f"{home}parts/new",
            f"<input type='hidden' name='part_no' value='{html.escape(part_no)}'>"
            f"<input type='hidden' name='stock_no' value='{html.escape(stock_no)}'>"
            + part_fields(values, ("description", "location")),
            "Add Part",
        )
        + "</div>",
        back=("parts", "Spare Parts"),
    )


@admins_only
async def part_edit(request: web.Request) -> web.Response:
    """Change a part's numbers, location or description."""
    home = request.app[HOME]
    part = find_part(request.match_info["id"])
    if part is None:
        raise web.HTTPNotFound()
    problem, values = "", dict(part)
    if request.method == "POST":
        sent = await request.post()
        values = {name: str(sent.get(name, "")) for name in PART_FIELDS}
        saved, status = await change_part(request[ACTOR], part, values)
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
        + remove_button(
            request, f"parts/{part['id']}/remove", f"part {part['part_no']}"
        )
        + "</div></div>",
        back=("parts", "Spare Parts"),
    )


@admins_only
async def part_remove(request: web.Request) -> web.Response:
    """Remove a part, or ask the owner to."""
    part = find_part(request.match_info["id"])
    if part is None:
        raise web.HTTPNotFound()
    if request.method == "POST":
        status = await remove_part(request[ACTOR], part)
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
        "<h1>Add Entry</h1>"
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
                    f"{SETTINGS.part_no_label} and {SETTINGS.stock_no_label}",
                ),
                ("task-lists/new", "list", "Task List", "Number and name"),
                ("library/new", "page", "Library", "A page or folder"),
            )
        )
        + "</div>",
        back=("admin", "Admin"),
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
        back=("task-lists", "Task Lists"),
    )


@admins_only
async def task_list_remove(request: web.Request) -> web.Response:
    """Remove a task list, or ask the owner to."""
    number = int(request.match_info["number"])
    name = DATA.task_lists.get(number)
    if name is None:
        raise web.HTTPNotFound()
    if request.method == "POST":
        status = await remove_task_list(request[ACTOR], number)
        raise done(request, "task-lists", status)
    return remove_page(
        request,
        f"task list {number} {name}",
        "task-lists",
        f"task-lists/{number}/remove",
    )
