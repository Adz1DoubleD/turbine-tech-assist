"""Content pages and folders, and the photos and PDFs attached to pages."""

import asyncio
import re
from pathlib import Path
from typing import Any

import sentry_sdk

from ..db import (
    attachment_add,
    attachments_remove,
    content_add,
    content_delete,
    content_update,
)
from ..helpers import is_owner, library_order, page_path
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from ..storage import r2
from ..store import DATA
from . import local_now
from .deletes import request_delete

MAX_TITLE = 60
MAX_BODY = 5000
MAX_FILE_BYTES = 20 * 1024 * 1024
FOLDERS = {"document": ("pdf", "pdf"), "photo": ("images", "jpg")}
BULLET = re.compile(r"^(?:[├└•*·–-]\s+|[├└•](?=\S))")
TITLE = re.compile(r"\*[^*]+\*")
SAVING = asyncio.Lock()


def tidy_text(body: str) -> str:
    """A page's text in the one format pages use: a *Title* line for a heading,
    "- " lines for bullets and a blank line between sections. Other bullet marks,
    "Heading:" lines and runs of plain lines are turned into that; a single
    line of its own stays as it is."""
    blocks = []
    for block in re.split(r"\n\s*\n", body.replace("\r\n", "\n").strip()):
        lines = [x.strip() for x in block.splitlines() if x.strip()]
        if not lines:
            continue
        while (
            len(lines) >= 3
            and TITLE.fullmatch(lines[0])
            and lines[1].startswith("*")
            and all(BULLET.match(x) for x in lines[2:])
        ):
            blocks.append(lines[0])
            lines = lines[1:]
        head, rest = lines[0], lines[1:]
        if rest and (
            TITLE.fullmatch(head)
            or (head.endswith(":") and not BULLET.match(head))
            or (head.startswith("*") and all(BULLET.match(x) for x in rest))
        ):
            blocks.append(
                "\n".join(
                    ["*" + head.removesuffix(":").replace("*", "").strip() + "*"]
                    + ["- " + BULLET.sub("", x, count=1).strip() for x in rest]
                )
            )
        elif len(lines) > 1 or BULLET.match(head):
            blocks.append(
                "\n".join("- " + BULLET.sub("", x, count=1).strip() for x in lines)
            )
        else:
            blocks.append(head)
    return "\n\n".join(blocks)


def where(node_id: int | None) -> str:
    """A content item's place, such as "Service › Oils", or "Library"."""
    nodes = {n["id"]: n for n in DATA.content}
    names: list[str] = []
    while node_id in nodes:
        names.insert(0, nodes[node_id]["title"])
        node_id = nodes[node_id]["parent_id"]
    return " › ".join(names) or "Library"


def folder_places(skip: set[int] | None = None) -> list[tuple[int, str]]:
    """Every folder something can go in, as its id and place such as
    "Service › Oils", in library order, leaving out the ids in skip."""
    return sorted(
        (
            (n["id"], where(n["id"]))
            for n in DATA.content
            if n["type"] == "folder" and n["id"] not in (skip or set())
        ),
        key=lambda p: [library_order(s) for s in p[1].split(" › ")],
    )


def find_node(node_id: int | str | None) -> dict[str, Any] | None:
    """The content item with this id, if there is one."""
    return next(
        (n for n in DATA.content if str(n["id"]) == str(node_id)),
        None,
    )


def has_file(node_id: int) -> bool:
    """Whether a page has a photo or PDF attached."""
    return any(a["node_id"] == node_id for a in DATA.attachments)


def title_problem(
    parent: int | None, title: str, node_id: int | None = None
) -> str | None:
    """Why a title can't be used in a folder, or None if it can. A page's
    address ends with its title in words, so no two in the same folder can
    share those words, and the site's own words (new, edit, remove) are kept."""
    wanted = page_path("library", {"title": title, "parent_id": parent})
    clash = next(
        (
            n
            for n in DATA.content
            if n["id"] != node_id and page_path("library", n) == wanted
        ),
        None,
    )
    if not 0 < len(title) <= MAX_TITLE:
        return f"Keep the title between 1 and {MAX_TITLE} characters."
    if wanted.rsplit("/", 1)[1] in ("", "new", "edit", "remove"):
        return "Choose a title with other words in it."
    if clash:
        return f"A library page called {clash['title']} is already in this folder."
    return None


def file_problem(kind: str | None, size: int) -> str | None:
    """Why a file can't be attached, or None if it can."""
    if kind not in FOLDERS:
        return "Only PDFs and photos can be added."
    if size > MAX_FILE_BYTES:
        return "That file is over 20 MB, which is too big."
    return None


async def add_item(
    user: Any,
    parent: int | None,
    kind: str,
    title: str,
    body: str | None = None,
    file: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Add a page or folder, with a file if given. Returns the new item, or None
    and why it wasn't added."""
    if not DATA.content_loaded:
        return None, "⚠️ The content didn't load, so it can't be changed."
    title = title.strip()
    body = tidy_text(body or "")
    async with SAVING:
        problem = title_problem(parent, title)
        if not problem and kind == "page" and len(body or "") > MAX_BODY:
            problem = f"Keep the text to {MAX_BODY} characters. It's {len(body or '')}."
        if problem:
            return None, f"⚠️ {problem}"
        node = await content_add(
            parent, kind, title, body if kind == "page" else None, user.id
        )
        DATA.content.append(node)
    if file:
        await attach(user, node, file)
    await send_notification_turbine_tech_assist(
        user, "content_added", where(node["id"]), path=page_path("library", node)
    )
    return node, f"✅ Added · {where(node['id'])}"


async def change_item(
    user: Any, node: dict[str, Any], field: str, value: str
) -> tuple[bool, str]:
    """Change a content item's title or a page's text, as one edit with one alert."""
    value = value.strip() if field == "title" else tidy_text(value)
    async with SAVING:
        if field == "title":
            problem = title_problem(node["parent_id"], value, node["id"])
        else:
            problem = (
                f"Keep the text to {MAX_BODY} characters. It's {len(value)}."
                if len(value) > MAX_BODY
                else None
            )
        if problem:
            return False, f"⚠️ {problem}"
        old = node[field]
        if (old or "") == value:
            return False, "ℹ️ No change."
        editor = user.id
        edited_at = local_now().strftime("%Y-%m-%d %H:%M")
        await content_update(node["id"], field, value, editor, edited_at, old)
        node[field] = value
        node["edits"] = (node.get("edits") or []) + [
            {"by": editor, "at": edited_at, "changes": {field: [old, value]}}
        ]
    await send_notification_turbine_tech_assist(
        user,
        "content_edited",
        where(node["id"]),
        message=f"Title: {old} → {value}" if field == "title" else "Text changed",
        undo=None
        if is_owner(user.id)
        else f"turbine:undo:content:{node['id']}:{len(node['edits']) - 1}",
        was=old,
        path=page_path("library", node),
    )
    return True, f"✅ Saved · {where(node['id'])}"


async def move_item(
    user: Any, node: dict[str, Any], parent: int | None
) -> tuple[bool, str]:
    """Move a page or folder into another folder, or onto the homepage when
    parent is None, as one edit with one alert. A folder can't go inside itself,
    and the title has to be free in the folder it goes to."""
    nodes = {n["id"]: n for n in DATA.content}
    if parent is not None and (nodes.get(parent) or {}).get("type") != "folder":
        return False, "⚠️ Pick a folder to move it to."
    above = parent
    while above in nodes:
        if above == node["id"]:
            return False, "⚠️ A folder can't go inside itself."
        above = nodes[above]["parent_id"]
    async with SAVING:
        old = node["parent_id"]
        if old == parent:
            return False, "ℹ️ No change."
        problem = title_problem(parent, node["title"], node["id"])
        if problem:
            return False, f"⚠️ {problem}"
        editor = user.id
        edited_at = local_now().strftime("%Y-%m-%d %H:%M")
        await content_update(node["id"], "parent_id", parent, editor, edited_at, old)
        node["parent_id"] = parent
        node["edits"] = (node.get("edits") or []) + [
            {"by": editor, "at": edited_at, "changes": {"parent_id": [old, parent]}}
        ]
    await send_notification_turbine_tech_assist(
        user,
        "content_edited",
        where(node["id"]),
        message=f"Moved from {where(old) if old else 'Homepage'}",
        undo=None
        if is_owner(user.id)
        else f"turbine:undo:content:{node['id']}:{len(node['edits']) - 1}",
        path=page_path("library", node),
    )
    return True, f"✅ Moved · {where(node['id'])}"


async def remove_item(user: Any, node: dict[str, Any]) -> str:
    """Delete a content item if the owner asks, or ask the owner for anyone else.
    A folder has to be empty first."""
    nodes = DATA.content
    if any(n["parent_id"] == node["id"] for n in nodes):
        return "⚠️ That folder has pages in it. Delete them first."
    label = where(node["id"])
    if not is_owner(user.id):
        return await request_delete(user, "content", node["id"], label)
    await content_delete(node["id"])
    nodes.remove(node)
    DATA.attachments[:] = [a for a in DATA.attachments if a["node_id"] != node["id"]]
    await send_notification_turbine_tech_assist(user, "content_deleted", label)
    return f"✅ Deleted · {label}"


async def attach(
    user: Any, node: dict[str, Any], file: dict[str, Any]
) -> dict[str, Any] | None:
    """Attach a file to a page: into R2 storage, or the files folder without R2.
    file has "type" ("photo" or "document") and its "data". None if it couldn't
    be saved anywhere."""
    folder, ext = FOLDERS[file["type"]]
    base = re.sub(r"\W+", "_", node["title"].lower()).strip("_") or "file"
    taken = {a["path"] for a in DATA.attachments}
    path, n = f"{folder}/{base}.{ext}", 2
    while path in taken or (
        SETTINGS.files_dir and (Path(SETTINGS.files_dir) / path).exists()
    ):
        path, n = f"{folder}/{base}_{n}.{ext}", n + 1

    kind = "application/pdf" if file["type"] == "document" else "image/jpeg"
    stored = bool(SETTINGS.r2_bucket) and (
        await r2("PUT", path, file["data"], kind) is not None
    )
    if not stored and SETTINGS.files_dir:
        target = Path(SETTINGS.files_dir) / path
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file["data"])
            stored = True
        except OSError as e:
            sentry_sdk.capture_exception(e)
    if not stored:
        return None

    attachment = await attachment_add(node["id"], file["type"], path, user.id)
    DATA.attachments.append(attachment)
    return attachment


async def set_file(user: Any, node: dict[str, Any], file: dict[str, Any]) -> str:
    """Add a file to a page, or replace its file if the owner does it."""
    replaced = 0
    if has_file(node["id"]):
        if not is_owner(user.id):
            return "⚠️ Only the owner can replace or remove a file."
        replaced = await attachments_remove(node["id"])
        DATA.attachments[:] = [
            a for a in DATA.attachments if a["node_id"] != node["id"]
        ]
    added = await attach(user, node, file)
    if added is None:
        return "⚠️ Couldn't save the file. Try again later."
    await send_notification_turbine_tech_assist(
        user,
        "content_edited",
        where(node["id"]),
        message="File replaced" if replaced else "File added",
        undo=None if is_owner(user.id) else f"turbine:undo:file:{added['id']}:0",
        path=page_path("library", node),
    )
    return f"✅ Saved · {where(node['id'])}"


async def remove_file(user: Any, node: dict[str, Any]) -> str:
    """The owner takes the file off a page; its text stays."""
    if not is_owner(user.id):
        return "⚠️ Only the owner can replace or remove a file."
    await attachments_remove(node["id"])
    DATA.attachments[:] = [a for a in DATA.attachments if a["node_id"] != node["id"]]
    await send_notification_turbine_tech_assist(
        user,
        "content_edited",
        where(node["id"]),
        message="File removed",
        path=page_path("library", node),
    )
    return f"✅ File removed · {where(node['id'])}"
