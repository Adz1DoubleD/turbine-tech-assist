"""Admin pages for the content: add, edit and delete pages and folders, and files."""

import html

from aiohttp import web

from ..actions.content import (
    MAX_BODY,
    MAX_TITLE,
    add_item,
    change_item,
    file_problem,
    find_node,
    has_file,
    remove_file,
    remove_item,
    set_file,
    where,
)
from ..settings import SETTINGS
from .core import ACTOR, HOME, OWNER, done, field, form, respond
from .manage import admins_only, remove_page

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
    """Add a page or folder, inside a folder or at the top."""
    home = request.app[HOME]
    raw_parent = request.query.get("parent", "0")
    parent = find_node(raw_parent)
    if raw_parent != "0" and (parent is None or parent["type"] != "folder"):
        raise web.HTTPNotFound()
    parent_id = parent["id"] if parent else None
    problem: str | None = ""
    values = {"kind": "page", "title": "", "body": ""}
    if request.method == "POST":
        sent = await request.post()
        values = {k: str(sent.get(k, "")) for k in values}
        file, problem = await upload(sent)
        if not problem:
            node, status = await add_item(
                request[ACTOR],
                parent_id,
                values["kind"] if values["kind"] in ("page", "folder") else "page",
                values["title"],
                values["body"],
                file if values["kind"] == "page" else None,
            )
            if node:
                raise done(request, f"library/{node['id']}", status)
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
        + form(
            request,
            f"{home}library/new?parent={parent_id or 0}",
            kinds
            + field(
                "Title", "title", values["title"], required=True, maxlength=MAX_TITLE
            )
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
            "Add",
        )
        + "</div>",
        back=(
            (f"library/{parent['id']}", parent["title"])
            if parent
            else ("#library", "Library")
        ),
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
    if request.method == "POST":
        sent = await request.post()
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
            request, f"library/{node['id']}", " ".join(statuses) or "ℹ️ No change."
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
            file_fields = (
                "<p class='muted'>Only the owner can replace or remove the file.</p>"
            )
    return respond(
        request,
        f"Edit {node['title']}",
        f"<h1>Edit {html.escape(where(node['id']))}</h1><div class='card'>"
        + form(
            request,
            f"{home}library/{node['id']}/edit",
            field("Title", "title", node["title"], required=True, maxlength=MAX_TITLE)
            + (
                field(
                    "Text",
                    "body",
                    node.get("body") or "",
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
        + f"<div class='actions'><a class='button quiet' href='{home}library/{node['id']}'>"
        "Cancel</a></div></div>",
        back=(f"library/{node['id']}", node["title"]),
    )


@admins_only
async def item_remove(request: web.Request) -> web.Response:
    """Delete a content item, or ask the owner to."""
    node = find_node(request.match_info["id"])
    if node is None:
        raise web.HTTPNotFound()
    if request.method == "POST":
        status = await remove_item(request[ACTOR], node)
        if not status.startswith("✅"):
            raise done(request, f"library/{node['id']}", status)
        raise done(
            request, f"library/{node['parent_id']}" if node["parent_id"] else "", status
        )
    return remove_page(
        request,
        where(node["id"]),
        f"library/{node['id']}",
        f"library/{node['id']}/remove",
    )
