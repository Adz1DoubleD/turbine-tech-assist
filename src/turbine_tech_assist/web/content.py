"""Admin pages for the content: add, edit and delete pages and folders, and files."""

import difflib
import html
from urllib.parse import urlencode

from aiohttp import web

from ..actions.content import (
    MAX_BODY,
    MAX_TITLE,
    add_item,
    change_item,
    file_problem,
    find_node,
    folder_places,
    has_file,
    move_item,
    remove_file,
    remove_item,
    set_file,
    title_problem,
    where,
)
from ..helpers import page_path
from ..settings import SETTINGS
from ..store import DATA
from .core import ACTOR, HOME, OWNER, ask_button, done, field, form, respond
from .manage import admins_only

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


@admins_only
async def item_new(request: web.Request) -> web.Response:
    """Add a page or folder in three steps: where it goes; its title, stopped if
    that folder already has it and shown similar ones from anywhere first; then
    what it is, its text and any file."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else request.query
    raw_parent = str(sent.get("parent") or request.query.get("parent", ""))
    parent = find_node(raw_parent) if raw_parent not in ("", "0") else None
    if raw_parent not in ("", "0") and (parent is None or parent["type"] != "folder"):
        raise web.HTTPNotFound()
    parent_id = parent["id"] if parent else None
    title = " ".join(str(sent.get("title", "")).split())
    back = (
        (page_path("library", parent), parent["title"])
        if parent
        else ("#library", "Library")
    )
    step = f"{home}library/new?parent={parent_id or 0}"
    place = (
        f"<p>In: <b>{html.escape(where(parent_id) if parent_id else 'Homepage')}</b> · "
        f"<a href='{step}'>Change</a></p>"
    )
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
                for pid, label in [(0, "Homepage"), *folder_places()]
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
            f"<h1>Add to {html.escape(where(parent_id))}</h1>"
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
            f"<h1>Add to {html.escape(where(parent_id))}</h1>"
            "<div class='card note'>The library already has something like "
            f"<b>{html.escape(title)}</b>. Is yours different?</div><ul class='list'>"
            + "".join(
                f"<li><a href='{home}{page_path('library', n)}'><span>"
                f"{html.escape(n['title'])}<span class='sub'>"
                + (
                    f"In {html.escape(where(n['parent_id']))}"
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
                raise done(request, page_path("library", node), status)
            problem = status
    kinds = "".join(
        f"<label><input type='radio' name='kind' value='{k}'"
        f"{' checked' if values['kind'] == k else ''}> {label}</label>"
        for k, label in (
            ("page", "Page: text people read, with a photo or PDF if you like"),
            ("folder", "Folder: a list of more pages"),
        )
    )
    return respond(
        request,
        "Add to Library",
        f"<h1>Add to {html.escape(where(parent_id))}</h1>"
        + (f"<div class='card note'>{html.escape(problem)}</div>" if problem else "")
        + "<div class='card'>"
        + place
        + f"<p>Title: <b>{html.escape(title)}</b> · <a href='{step}'>Change</a></p>"
        + ask_button(
            request,
            f"library/new?parent={parent_id or 0}",
            "Add",
            f'Add "{title}" to '
            + (where(parent_id) if parent_id else "the homepage")
            + "?",
            "Yes, Add",
            "It goes live for everyone straight away.",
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


@admins_only
async def item_edit(request: web.Request) -> web.Response:
    """Change a content item's title, or a page's text and file."""
    home = request.app[HOME]
    node = find_node(request.match_info["id"])
    if node is None:
        raise web.HTTPNotFound()
    is_page = node["type"] == "page"
    attached = has_file(node["id"])
    typed = {"title": node["title"], "body": node.get("body") or ""}
    problem = None
    if request.method == "POST":
        sent = await request.post()
        typed = {k: str(sent.get(k, "")) for k in typed}
        new_title = " ".join(typed["title"].split())
        if new_title != node["title"]:
            problem = title_problem(node["parent_id"], new_title, node["id"])
    if request.method == "POST" and not problem:
        statuses = []
        for name in ("title", "body") if is_page else ("title",):
            saved, status = await change_item(
                request[ACTOR], node, name, str(sent.get(name, ""))
            )
            if saved or not status.startswith("ℹ️"):
                statuses.append(status)
        file, problem = await upload(sent) if is_page else (None, None)
        if problem:
            statuses.append(f"⚠️ {problem}")
        elif file:
            statuses.append(await set_file(request[ACTOR], node, file))
        elif sent.get("remove_file") and attached:
            statuses.append(await remove_file(request[ACTOR], node))
        raise done(
            request, page_path("library", node), " ".join(statuses) or "ℹ️ No change."
        )
    owner = request[OWNER]
    file_fields = ""
    if is_page and SETTINGS.files_dir:
        if not attached:
            file_fields = FILE_FIELD
        elif owner:
            file_fields = (
                FILE_FIELD.replace(
                    "(optional", "to replace the one there now (optional"
                )
                + "<label><input type='checkbox' name='remove_file' value='1'>"
                "Remove the file that's there now</label>"
            )
        else:
            file_fields = "<p class='muted'>You can't replace or remove the file.</p>"
    return respond(
        request,
        f"Edit {node['title']}",
        f"<h1>Edit {html.escape(where(node['id']))}</h1>"
        + (f"<div class='card note'>{html.escape(problem)}</div>" if problem else "")
        + "<div class='card'>"
        + form(
            request,
            f"{home}library/{node['id']}/edit",
            field("Title", "title", typed["title"], required=True, maxlength=MAX_TITLE)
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
            "Save",
        )
        + "<div class='actions'>"
        f"<a class='button quiet' href='{home}{page_path('library', node)}'>"
        "Cancel</a></div></div>",
        back=(page_path("library", node), node["title"]),
    )


@admins_only
async def item_move(request: web.Request) -> web.Response:
    """Pick the folder a page or folder goes in, or the homepage."""
    home = request.app[HOME]
    node = find_node(request.match_info["id"])
    if node is None:
        raise web.HTTPNotFound()
    problem = ""
    if request.method == "POST":
        sent = await request.post()
        moved, status = await move_item(
            request[ACTOR], node, int(str(sent.get("parent") or 0)) or None
        )
        if moved or status.startswith("ℹ️"):
            raise done(request, page_path("library", node), status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    inside, more = set(), {node["id"]}
    while more:
        inside |= more
        more = {n["id"] for n in DATA.content if n["parent_id"] in more}
    places = [(0, "Homepage")] * (node["parent_id"] is not None) + folder_places(
        inside | {node["parent_id"]}
    )
    return respond(
        request,
        f"Move {node['title']}",
        f"<h1>Move {html.escape(node['title'])}</h1>"
        f"<p class='muted'>Now in: "
        f"{html.escape(where(node['parent_id']) if node['parent_id'] else 'Homepage')}"
        "</p>"
        + problem
        + (
            "<div class='card'>"
            + form(
                request,
                f"{home}library/{node['id']}/move",
                "<label>Move to<select name='parent'>"
                + "".join(
                    f"<option value='{pid}'>{html.escape(label)}</option>"
                    for pid, label in places
                )
                + "</select></label>",
                "Move",
            )
            + "</div>"
            if places
            else "<div class='card'>There's nowhere else to move it.</div>"
        ),
        back=(page_path("library", node), node["title"]),
    )


@admins_only
async def item_remove(request: web.Request) -> web.Response:
    """Delete a content item, or ask the owner to."""
    node = find_node(request.match_info["id"])
    if node is None:
        raise web.HTTPNotFound()
    status = await remove_item(request[ACTOR], node)
    if not status.startswith("✅"):
        raise done(request, page_path("library", node), status)
    raise done(
        request,
        page_path("library", parent)
        if (parent := find_node(str(node["parent_id"])))
        else "",
        status,
    )
