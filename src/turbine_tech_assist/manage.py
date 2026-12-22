"""Pages to add, edit and remove fault codes, spare parts and task lists.
Admins' changes go live straight away; anyone else's wait for an admin, and
they can keep changing a waiting one of their own."""

import html
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any
from urllib.parse import quote, urlencode

from aiohttp import web

from .actions import approvals
from .actions.codes import add_code, change_code, remove_code
from .actions.parts import (
    OPTIONAL_FIELDS,
    PART_FIELDS,
    add_part,
    change_part,
    clean_part_value,
    part_label,
    remove_part,
)
from .actions.task_lists import (
    add_task_list,
    change_task_list,
    check_task_list,
    remove_task_list,
)
from .core import (
    ACTOR,
    ADMIN,
    HOME,
    USER,
    ask_button,
    done,
    field,
    form,
    remove_button,
    respond,
)
from .helpers import page_path
from .icons import PATHS, SVG
from .settings import SETTINGS
from .store import DATA

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]
WAITING_PAGE = "waiting"


def admins_only(handler: Handler) -> Handler:
    """Turn away anyone who isn't an admin."""

    @wraps(handler)
    async def check(request: web.Request) -> web.StreamResponse:
        if not request[ADMIN]:
            raise web.HTTPForbidden(text="Only admins can do that.")
        return await handler(request)

    return check


def editable(request: web.Request, kind: str, key: Any) -> dict[str, Any]:
    """The live entry the address names, or the person's own waiting one, or a
    Not Found page."""
    row = approvals.editable(kind, key, request[USER])
    if row is None:
        raise web.HTTPNotFound()
    return row


def going_live(request: web.Request) -> tuple[str, str]:
    """What the confirm popup on an Add form says will happen, and its yes."""
    if request[ADMIN]:
        return "It goes live for everyone straight away.", "Yes, Add"
    return "An admin checks it before it goes live.", "Send for Approval"


def save_label(request: web.Request, row: dict[str, Any]) -> str:
    """The Save button: Send for Approval when a user edits something live."""
    return "Send for Approval" if not request[ADMIN] and not row.get("kind") else "Save"


def waiting_note(request: web.Request, row: dict[str, Any]) -> str:
    """The line on an edit page while a change to it waits for approval."""
    if row.get("kind"):
        return (
            "<div class='card note'>⏳ Waiting for approval. Only you can see it.</div>"
        )
    if row.get("pending") and request[ADMIN]:
        return (
            "<div class='card note'>⏳ A change to this is waiting for approval. "
            "Saving or removing it here declines that change.</div>"
        )
    if row.get("pending"):
        return (
            "<div class='card note'>⏳ A change to this is waiting for approval. "
            "No other change can be sent until it's decided.</div>"
        )
    return ""


def after(row: dict[str, Any], status: str, path: str) -> str:
    """Where to go after saving: Waiting for Approval for anything sent for
    approval or still waiting, else the entry."""
    return WAITING_PAGE if status.startswith("⏳") or row.get("kind") else path


async def withdraw_own(request: web.Request, kind: str, row: dict[str, Any]) -> None:
    """Removing your own waiting entry takes it back."""
    message = await approvals.withdraw(
        request[ACTOR], f"new:{kind}:{approvals.key_of(kind, row)}"
    )
    raise done(request, WAITING_PAGE, message)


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
        entry, status = await add_code(request[ACTOR], code, advice, parts)
        if entry:
            raise done(request, after(entry, status, page_path("codes", entry)), status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    detail, yes = going_live(request)
    return respond(
        request,
        "Add Fault Code",
        f"<h1>Add Fault Code</h1>{problem}<div class='card'>"
        f"<p>Code: <b>{html.escape(code)}</b> · "
        f"<a href='{home}codes/new'>Change</a></p>"
        + ask_button(
            request,
            "codes/new",
            "Add Fault Code",
            "Add fault code {code}?",
            yes,
            detail,
            "",
            safe=True,
            fields=f"<input type='hidden' name='code' value='{html.escape(code)}'>"
            + field("Advice", "advice", advice, "textarea")
            + field("Parts", "parts", parts, "textarea"),
        )
        + "</div>",
        back=("codes", "Fault Codes"),
    )


async def code_edit(request: web.Request) -> web.Response:
    """Change a code's advice and parts."""
    home = request.app[HOME]
    code = editable(request, "code", request.match_info["id"])
    if request.method == "POST":
        sent = await request.post()
        _, status = await change_code(
            request[ACTOR],
            code,
            str(sent.get("advice", "")),
            str(sent.get("parts", "")),
        )
        raise done(request, after(code, status, page_path("codes", code)), status)
    back = (
        (WAITING_PAGE, "Waiting for Approval")
        if code.get("kind")
        else (page_path("codes", code), f"Fault code {code['code']}")
    )
    return respond(
        request,
        f"Edit {code['code']}",
        f"<h1>Edit fault code <code>{html.escape(str(code['code']))}</code></h1>"
        + waiting_note(request, code)
        + "<div class='card'>"
        + (
            ""
            if code.get("pending") and not request[ADMIN]
            else form(
                request,
                f"{home}codes/{code['id']}/edit",
                field("Advice", "advice", code.get("advice") or "", "textarea")
                + field("Parts", "parts", code.get("parts") or "", "textarea"),
                save_label(request, code),
            )
        )
        + "<div class='actions'>"
        f"<a class='button quiet' href='{home}{back[0]}'>Cancel</a>"
        + (
            ask_button(
                request,
                f"codes/{code['id']}/remove",
                "Withdraw",
                "Withdraw it?",
                "Withdraw",
                style="quiet",
            )
            if code.get("kind")
            else ""
        )
        + "</div></div>",
        back=back,
    )


async def code_remove(request: web.Request) -> web.Response:
    """Remove a code (admins only); your own waiting code is taken back."""
    code = editable(request, "code", request.match_info["id"])
    if code.get("kind"):
        await withdraw_own(request, "code", code)
    status = await remove_code(request[ACTOR], code)
    raise done(request, after(code, status, ""), status)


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
        part, status = await add_part(request[ACTOR], **values)
        if part:
            raise done(
                request,
                after(part, status, f"parts?q={quote(part['part_no'])}"),
                status,
            )
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    detail, yes = going_live(request)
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
        + ask_button(
            request,
            "parts/new",
            "Add Part",
            "Add part {part_no}?",
            yes,
            detail,
            "",
            safe=True,
            fields=f"<input type='hidden' name='part_no' value='{html.escape(part_no)}'>"
            f"<input type='hidden' name='stock_no' value='{html.escape(stock_no)}'>"
            + part_fields(values, ("description", "location")),
        )
        + "</div>",
        back=("parts", "Spare Parts"),
    )


async def part_edit(request: web.Request) -> web.Response:
    """Change a part's numbers, location or description."""
    home = request.app[HOME]
    part = editable(request, "part", request.match_info["id"])
    problem, values = "", dict(part)
    if request.method == "POST":
        sent = await request.post()
        values = {name: str(sent.get(name, "")) for name in PART_FIELDS}
        saved, status = await change_part(request[ACTOR], part, values)
        if saved or status.startswith("ℹ️"):
            raise done(request, after(part, status, f"parts/{part['id']}/edit"), status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    back = (
        (WAITING_PAGE, "Waiting for Approval")
        if part.get("kind")
        else ("parts", "Spare Parts")
    )
    return respond(
        request,
        f"Edit {part['part_no']}",
        f"<h1>Edit part <code>{html.escape(part['part_no'])}</code></h1>{problem}"
        + waiting_note(request, part)
        + "<div class='card'>"
        + (
            ""
            if part.get("pending") and not request[ADMIN]
            else form(
                request,
                f"{home}parts/{part['id']}/edit",
                part_fields(values),
                save_label(request, part),
            )
        )
        + "<div class='actions'>"
        f"<a class='button quiet' href='{home}{back[0]}'>Cancel</a>"
        + (
            ask_button(
                request,
                f"parts/{part['id']}/remove",
                "Withdraw",
                "Withdraw it?",
                "Withdraw",
                style="quiet",
            )
            if part.get("kind")
            else ""
            if part.get("pending") and not request[ADMIN]
            else remove_button(
                request, f"parts/{part['id']}/remove", f"part {part['part_no']}"
            )
        )
        + "</div></div>",
        back=back,
    )


async def part_remove(request: web.Request) -> web.Response:
    """Remove a part (admins only); your own waiting part is taken back."""
    part = editable(request, "part", request.match_info["id"])
    if part.get("kind"):
        await withdraw_own(request, "part", part)
    status = await remove_part(request[ACTOR], part)
    raise done(request, after(part, status, "parts"), status)


async def add_entry(request: web.Request) -> web.Response:
    """Choose what to add. Everyone can; a user's waits for an admin."""
    home = request.app[HOME]
    return respond(
        request,
        "Add Entry",
        "<h1>Add Entry</h1>"
        + (
            "<p class='muted'>What are you adding?</p>"
            if request[ADMIN]
            else "<p class='muted'>What are you adding? An admin checks it before "
            "it goes live.</p>"
        )
        + "<div class='tiles'>"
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
    )


async def task_list_new(request: web.Request) -> web.Response:
    """Add a task list, asking first. A number that's already used is refused."""
    sent = await request.post() if request.method == "POST" else request.query
    number, name = str(sent.get("number", "")), str(sent.get("name", ""))
    fields = field(
        "Task list number", "number", number, inputmode="numeric", required=True
    )
    fields += field("Name", "name", name, maxlength=160, required=True)
    problem = ""
    if request.method == "POST":
        checked, status = check_task_list(number, name)
        if checked is not None:
            added, status = await add_task_list(request[ACTOR], number, name)
            if added:
                raise done(request, after({}, status, "task-lists"), status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    detail, yes = going_live(request)
    return respond(
        request,
        "Add Task List",
        f"<h1>Add Task List</h1>{problem}<div class='card'>"
        + ask_button(
            request,
            "task-lists/new",
            "Add Task List",
            "Add task list {number}?",
            yes,
            detail,
            "",
            safe=True,
            fields=fields,
        )
        + "</div>",
        back=("task-lists", "Task Lists"),
    )


async def task_list_edit(request: web.Request) -> web.Response:
    """Rename a task list."""
    home = request.app[HOME]
    row = editable(request, "task_list", int(request.match_info["number"]))
    problem = ""
    if request.method == "POST":
        name = str((await request.post()).get("name", ""))
        saved, status = await change_task_list(request[ACTOR], row, name)
        if saved or status.startswith("ℹ️"):
            raise done(request, after(row, status, "task-lists"), status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    back = (
        (WAITING_PAGE, "Waiting for Approval")
        if row.get("kind")
        else ("task-lists", "Task Lists")
    )
    return respond(
        request,
        f"Edit task list {row['number']}",
        f"<h1>Edit task list {row['number']}</h1>{problem}"
        + waiting_note(request, row)
        + "<div class='card'>"
        + (
            ""
            if row.get("pending") and not request[ADMIN]
            else form(
                request,
                f"{home}task-lists/{row['number']}/edit",
                field("Name", "name", row["name"], maxlength=160, required=True),
                save_label(request, row),
            )
        )
        + "<div class='actions'>"
        f"<a class='button quiet' href='{home}{back[0]}'>Cancel</a>"
        + (
            ask_button(
                request,
                f"task-lists/{row['number']}/remove",
                "Withdraw",
                "Withdraw it?",
                "Withdraw",
                style="quiet",
            )
            if row.get("kind")
            else ""
            if row.get("pending") and not request[ADMIN]
            else remove_button(
                request,
                f"task-lists/{row['number']}/remove",
                f"task list {row['number']}",
            )
        )
        + "</div></div>",
        back=back,
    )


async def task_list_remove(request: web.Request) -> web.Response:
    """Remove a task list (admins only); your own waiting one is taken
    back."""
    row = editable(request, "task_list", int(request.match_info["number"]))
    if row.get("kind"):
        await withdraw_own(request, "task_list", row)
    status = await remove_task_list(request[ACTOR], row)
    raise done(request, after(row, status, "task-lists"), status)
