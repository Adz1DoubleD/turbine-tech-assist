"""Pages to add, edit, move and remove Library pages and folders, and a page's
file. Admins' changes go live straight away; anyone else's wait for an admin.
A user can keep building inside their own waiting folder."""

import difflib
import html
from typing import Any
from urllib.parse import urlencode

from aiohttp import web

from .actions import approvals
from .actions.content import (
    MAX_BODY,
    MAX_TITLE,
    add_item,
    change_item,
    file_problem,
    folder_places,
    has_file,
    remove_file,
    remove_item,
    set_file,
    title_problem,
    waiting_file,
)
from .core import ACTOR, ADMIN, HOME, USER, ask_button, done, field, form, respond
from .helpers import page_path
from .manage import (
    WAITING_PAGE,
    after,
    editable,
    going_live,
    save_label,
    waiting_note,
    withdraw_own,
)
from .settings import SETTINGS
from .store import DATA

FORMATTING = (
    "<p class='hint'>"
    + "".join(
        f"<code>{html.escape(example)}</code>"
        for example in (
            "*Heading*",
            "- Bullet",
            "*bold*",
            "_italic_",
            "[link](https://…)",
        )
    )
    + "</p>"
)
EXAMPLE = "*Heading*&#10;- First point&#10;- Second point"
FILE_FIELD = (
    "<label>Photo or PDF (optional, up to 20 MB)"
    "<input type='file' name='file' accept='application/pdf,image/*'></label>"
)


async def upload(sent: object) -> tuple[dict | None, str | None]:
    """The photo or PDF sent with a form, as a file to attach, or why it can't be."""
    part = getattr(sent, "get", lambda k: None)("file")
    if part is None or not getattr(part, "filename", ""):
        return None, None
    data = part.file.read()
    kind = (
        "document"
        if part.content_type == "application/pdf"
        else "photo"
        if part.content_type.startswith("image/")
        else None
    )
    problem = file_problem(kind, len(data))
    return (None, problem) if problem else ({"type": kind, "data": data}, None)


def back_to(node: dict[str, Any]) -> tuple[str, str]:
    """The page above an item's edit pages: the item, or Waiting for Approval while
    it's waiting."""
    if node.get("kind"):
        return WAITING_PAGE, "Waiting for Approval"
    return page_path("library", node), node["title"]


async def item_new(request: web.Request) -> web.Response:
    """Add a page or folder in three steps: where it goes; its title, stopped if
    that folder already has it and shown similar ones from anywhere first; then
    what it is, its text and any file."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    raw_parent = str(sent.get("parent") or request.query.get("parent", ""))
    parent = (
        editable(request, "library", raw_parent)
        if raw_parent not in ("", "0")
        else None
    )
    if parent is not None and (
        parent["type"] != "folder" or (parent.get("kind") and request[ADMIN])
    ):
        raise web.HTTPNotFound()
    parent_id = parent["id"] if parent else None
    where = approvals.place(parent_id, request[USER]) if parent_id else "Homepage"
    title = " ".join(str(sent.get("title", "")).split())
    back = back_to(parent) if parent else ("#library", "Library")
    step = f"{home}library/new?parent={parent_id or 0}"
    place = f"<p>In: <b>{html.escape(where)}</b> · <a href='{step}'>Change</a></p>"
    if not title:
        return respond(
            request,
            "Add to Library",
            "<h1>Add to Library</h1><div class='card'>"
            f"<form method='get' action='{home}library/new'>"
            "<label>Where<select name='parent'>"
            + "".join(
                f"<option value='{pid}'"
                + (" selected" if pid == (parent_id or 0) else "")
                + f">{html.escape(label)}</option>"
                for pid, label in [
                    (0, "Homepage"),
                    *folder_places(None, None if request[ADMIN] else request[USER]),
                ]
            )
            + "</select></label>"
            + field(
                "Title", "title", "", required=True, maxlength=MAX_TITLE, autofocus=True
            )
            + "<button type='submit'>Next</button></form></div>",
            back=back,
        )
    wanted = page_path("library", {"title": title, "parent_id": parent_id})
    problem = title_problem(parent_id, title)
    if problem and request.method == "GET":
        return respond(
            request,
            "Add to Library",
            f"<h1>Add to {html.escape(where)}</h1>"
            f"<div class='card note'>{html.escape(problem)}</div><div class='actions'>"
            + (
                f"<a class='button' href='{home}{wanted}'>Open It</a>"
                if any(page_path("library", n) == wanted for n in DATA.content)
                else ""
            )
            + f"<a class='button quiet' href='{step}'>Choose a Different Title</a></div>",
            back=back,
        )
    similar = [
        n
        for n in DATA.content
        if difflib.SequenceMatcher(None, title.lower(), n["title"].lower()).ratio()
        >= 0.75
        or (
            min(len(title), len(n["title"])) >= 4
            and (
                title.lower() in n["title"].lower()
                or n["title"].lower() in title.lower()
            )
        )
    ]
    if similar and request.method == "GET" and not sent.get("sure"):
        return respond(
            request,
            "Add to Library",
            f"<h1>Add to {html.escape(where)}</h1>"
            "<div class='card note'>The library already has something like "
            f"<b>{html.escape(title)}</b>. Is yours different?</div><ul class='list'>"
            + "".join(
                f"<li><a href='{home}{page_path('library', n)}'><span>"
                f"{html.escape(n['title'])}<span class='sub'>"
                + (
                    f"In {html.escape(approvals.place(n['parent_id']))}"
                    if n["parent_id"]
                    else "On the homepage"
                )
                + "</span></span></a></li>"
                for n in similar
            )
            + "</ul><div class='actions'>"
            f"<a class='button' href='{step}&amp;"
            + html.escape(urlencode({"title": title, "sure": "1"}))
            + "'>Carry On</a>"
            f"<a class='button quiet' href='{step}'>Choose a Different Title</a></div>",
            back=back,
        )
    values = {"kind": "page", "body": ""}
    if request.method == "POST":
        values = {k: str(sent.get(k, "")) for k in values}
        file, problem = await upload(sent)
        if not problem:
            node, status = await add_item(
                request[ACTOR],
                parent_id,
                values["kind"] if values["kind"] in ("page", "folder") else "page",
                title,
                values["body"],
                file if values["kind"] == "page" else None,
            )
            if node:
                raise done(
                    request,
                    page_path("library", node) if request[ADMIN] else WAITING_PAGE,
                    status,
                )
            problem = status
    kinds = "".join(
        f"<label><input type='radio' name='kind' value='{k}'"
        f"{' checked' if values['kind'] == k else ''}> {label}</label>"
        for k, label in (
            ("page", "Page: text people read, with a photo or PDF if you like"),
            ("folder", "Folder: a list of more pages"),
        )
    )
    detail, yes = going_live(request)
    if parent and parent.get("kind"):
        detail, yes = "It goes in with your folder, for an admin to check.", "Yes, Add"
    return respond(
        request,
        "Add to Library",
        f"<h1>Add to {html.escape(where)}</h1>"
        + (f"<div class='card note'>{html.escape(problem)}</div>" if problem else "")
        + "<div class='card'>"
        + place
        + f"<p>Title: <b>{html.escape(title)}</b> · <a href='{step}'>Change</a></p>"
        + ask_button(
            request,
            f"library/new?parent={parent_id or 0}",
            "Add",
            f'Add "{title}" to ' + (where if parent_id else "the homepage") + "?",
            yes,
            detail,
            "",
            safe=True,
            fields=f"<input type='hidden' name='title' value='{html.escape(title)}'>"
            + kinds
            + "<div class='page-only'>"
            + field(
                "Text",
                "body",
                values["body"],
                "textarea",
                maxlength=MAX_BODY,
                rows=8,
                placeholder=EXAMPLE,
            )
            + FORMATTING
            + (FILE_FIELD if SETTINGS.files_dir else "")
            + "</div>",
        )
        + "</div>",
        back=back,
    )


async def item_edit(request: web.Request) -> web.Response:
    """Change an item's title, or a page's text and file."""
    home = request.app[HOME]
    node = editable(request, "library", request.match_info["id"])
    is_page = node["type"] == "page"
    attached = has_file(node["id"])
    pending_file = waiting_file(node["id"])
    typed = {"title": node["title"], "body": node.get("body") or ""}
    problem: str | None = None
    if request.method == "POST":
        sent = await request.post()
        typed = {k: str(sent.get(k, "")) for k in typed}
        statuses = []
        saved, status = await change_item(
            request[ACTOR],
            node,
            {
                "title": " ".join(typed["title"].split()),
                **({"body": typed["body"]} if is_page else {}),
            },
        )
        if status.startswith("⚠️"):
            problem = status
        elif saved or not status.startswith("ℹ️"):
            statuses.append(status)
        file, bad_file = await upload(sent) if is_page else (None, None)
        if bad_file:
            statuses.append(f"⚠️ {bad_file}")
        elif file:
            statuses.append(await set_file(request[ACTOR], node, file))
        elif sent.get("remove_file") and attached:
            statuses.append(await remove_file(request[ACTOR], node))
        message = " ".join(statuses) or "ℹ️ No change."
        if not problem:
            raise done(
                request,
                WAITING_PAGE
                if node.get("kind") or "⏳" in message
                else page_path("library", node),
                message,
            )
    file_fields = ""
    if is_page and (SETTINGS.files_dir):
        if pending_file and pending_file["added_by"] != request[USER]:
            file_fields = (
                "<p class='muted'>A file for this page is waiting for approval.</p>"
            )
        elif not attached:
            file_fields = FILE_FIELD
        else:
            file_fields = FILE_FIELD.replace(
                "(optional", "to replace the one there now (optional"
            ) + (
                "<label><input type='checkbox' name='remove_file' value='1'>"
                "Remove the file that's there now</label>"
                if request[ADMIN]
                else ""
            )
    return respond(
        request,
        f"Edit {node['title']}",
        f"<h1>Edit {html.escape(approvals.place(node['id'], request[USER]))}</h1>"
        + (f"<div class='card note'>{html.escape(problem)}</div>" if problem else "")
        + waiting_note(request, node)
        + "<div class='card'>"
        + (
            ""
            if node.get("pending") and not request[ADMIN]
            else form(
                request,
                f"{home}library/{node['id']}/edit",
                field(
                    "Title", "title", typed["title"], required=True, maxlength=MAX_TITLE
                )
                + (
                    field(
                        "Text",
                        "body",
                        typed["body"],
                        "textarea",
                        maxlength=MAX_BODY,
                        rows=12,
                        placeholder=EXAMPLE,
                    )
                    + FORMATTING
                    if is_page
                    else ""
                )
                + file_fields,
                save_label(request, node),
            )
        )
        + "<div class='actions'>"
        f"<a class='button quiet' href='{home}{back_to(node)[0]}'>Cancel</a></div></div>",
        back=back_to(node),
    )


async def item_move(request: web.Request) -> web.Response:
    """Pick the folder a live page or folder goes in, or the homepage. A user's
    move waits for an admin."""
    home = request.app[HOME]
    node = editable(request, "library", request.match_info["id"])
    if node.get("kind"):
        raise web.HTTPNotFound()
    problem = ""
    if request.method == "POST":
        sent = await request.post()
        moved, status = await change_item(
            request[ACTOR],
            node,
            {"parent_id": int(str(sent.get("parent") or 0)) or None},
        )
        if moved or status.startswith("ℹ️"):
            raise done(request, after(node, status, page_path("library", node)), status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    inside, more = set(), {node["id"]}
    while more:
        inside |= more
        more = {n["id"] for n in DATA.content if n["parent_id"] in more}
    choices = [(0, "Homepage")] * (node["parent_id"] is not None) + folder_places(
        inside | {node["parent_id"]}
    )
    return respond(
        request,
        f"Move {node['title']}",
        f"<h1>Move {html.escape(node['title'])}</h1>"
        f"<p class='muted'>Now in: "
        + html.escape(
            approvals.place(node["parent_id"]) if node["parent_id"] else "Homepage"
        )
        + "</p>"
        + problem
        + waiting_note(request, node)
        + (
            "<div class='card'>"
            + form(
                request,
                f"{home}library/{node['id']}/move",
                "<label>Move to<select name='parent'>"
                + "".join(
                    f"<option value='{pid}'>{html.escape(label)}</option>"
                    for pid, label in choices
                )
                + "</select></label>",
                "Move" if request[ADMIN] else "Send for Approval",
            )
            + "</div>"
            if choices and not (node.get("pending") and not request[ADMIN])
            else ""
            if node.get("pending") and not request[ADMIN]
            else "<div class='card'>There's nowhere else to move it.</div>"
        ),
        back=(page_path("library", node), node["title"]),
    )


async def item_remove(request: web.Request) -> web.Response:
    """Delete an item (admins only); your own waiting item is taken back,
    with everything in it."""
    node = editable(request, "library", request.match_info["id"])
    if node.get("kind"):
        if approvals.top(node) is node:
            await withdraw_own(request, "library", node)
        await approvals.throw_away({"rows": approvals.inside(node)})
        raise done(request, WAITING_PAGE, "✅ Removed from your folder.")
    status = await remove_item(request[ACTOR], node)
    if not status.startswith("✅"):
        raise done(request, after(node, status, page_path("library", node)), status)
    parent = next((n for n in DATA.content if n["id"] == node["parent_id"]), None)
    raise done(request, page_path("library", parent) if parent else "", status)
