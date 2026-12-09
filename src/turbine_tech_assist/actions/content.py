"""Content pages and folders, and the photos and PDFs attached to pages."""

import re
from pathlib import Path
from typing import Any

import sentry_sdk

from ..db import (
    attachment_add,
    attachment_status,
    attachments_remove,
    content_add,
    content_delete,
    content_update,
)
from ..helpers import is_owner
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from ..storage import r2
from . import actor_name, local_now
from .deletes import request_delete

MAX_TITLE = 60
MAX_BODY = 3000
MAX_FILE_BYTES = 20 * 1024 * 1024
FOLDERS = {"document": ("pdf", "pdf"), "photo": ("images", "jpg")}


def where(node_id: int | None) -> str:
    """A content item's place, such as "Service › Oils", or "Content"."""
    nodes = {n["id"]: n for n in (SETTINGS.content_items or {}).get("nodes", [])}
    names: list[str] = []
    while node_id in nodes:
        names.insert(0, nodes[node_id]["title"])
        node_id = nodes[node_id]["parent_id"]
    return " › ".join(names) or "Content"


def find_node(node_id: int | str | None) -> dict[str, Any] | None:
    """The content item with this id, if there is one."""
    return next(
        (
            n
            for n in (SETTINGS.content_items or {}).get("nodes", [])
            if str(n["id"]) == str(node_id)
        ),
        None,
    )


def has_file(node_id: int) -> bool:
    """Whether a page has a photo or PDF attached."""
    return any(
        a["node_id"] == node_id
        for a in (SETTINGS.content_items or {}).get("attachments", [])
    )


def title_problem(
    parent: int | None, title: str, node_id: int | None = None
) -> str | None:
    """Why a title can't be used in a folder, or None if it can."""
    taken = [
        n["title"].lower()
        for n in (SETTINGS.content_items or {}).get("nodes", [])
        if n["parent_id"] == parent and n["id"] != node_id
    ] + ([] if parent else ["io boards"])
    if not 0 < len(title) <= MAX_TITLE:
        return f"Keep the title between 1 and {MAX_TITLE} characters."
    if any(c in title for c in "*_`["):
        return "Titles can't contain * _ ` or [."
    if title.lower() in taken:
        return "Something with that title is already there."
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
    if SETTINGS.content_items is None:
        return None, "⚠️ The content didn't load, so it can't be changed."
    title = title.strip()
    problem = title_problem(parent, title)
    if not problem and kind == "page" and len(body or "") > MAX_BODY:
        problem = f"Keep the text to {MAX_BODY} characters. It's {len(body or '')}."
    if problem:
        return None, f"⚠️ {problem}"
    node = await content_add(
        parent, kind, title, body if kind == "page" else None, user.id
    )
    SETTINGS.content_items["nodes"].append(node)
    if file:
        await attach(user, node, file)
    await send_notification_turbine_tech_assist(
        user, "content_added", where(node["id"])
    )
    return node, f"✅ Added · {where(node['id'])}"


async def change_item(
    user: Any, node: dict[str, Any], field: str, value: str
) -> tuple[bool, str]:
    """Change a content item's title or a page's text, as one edit with one alert."""
    value = value.strip()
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
    editor = actor_name(user)
    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    await content_update(node["id"], field, value, user.id, editor, edited_at, old)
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
    )
    return True, f"✅ Saved · {where(node['id'])}"


async def remove_item(bot_data: dict, user: Any, node: dict[str, Any]) -> str:
    """Delete a content item if the owner asks, or ask the owner for anyone else.
    A folder has to be empty first."""
    nodes = SETTINGS.content_items["nodes"]
    if any(n["parent_id"] == node["id"] for n in nodes):
        return "⚠️ That folder has pages in it. Delete them first."
    label = where(node["id"])
    if not is_owner(user.id):
        return await request_delete(bot_data, user, "content", node["id"], label)
    await content_delete(node["id"])
    nodes.remove(node)
    SETTINGS.content_items["attachments"][:] = [
        a for a in SETTINGS.content_items["attachments"] if a["node_id"] != node["id"]
    ]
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
    taken = {a["path"] for a in SETTINGS.content_items["attachments"]}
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

    attachment = await attachment_add(node["id"], file["type"], "", "", path, user.id)
    await attachment_status(attachment["id"], "saved")
    attachment["status"] = "saved"
    SETTINGS.content_items["attachments"].append(attachment)
    return attachment


async def set_file(user: Any, node: dict[str, Any], file: dict[str, Any]) -> str:
    """Add a file to a page, or replace its file if the owner does it."""
    replaced = 0
    if has_file(node["id"]):
        if not is_owner(user.id):
            return "⚠️ Only the owner can replace or remove a file."
        replaced = await attachments_remove(node["id"])
        SETTINGS.content_items["attachments"][:] = [
            a
            for a in SETTINGS.content_items["attachments"]
            if a["node_id"] != node["id"]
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
    )
    return f"✅ Saved · {where(node['id'])}"


async def remove_file(user: Any, node: dict[str, Any]) -> str:
    """The owner takes the file off a page; its text stays."""
    if not is_owner(user.id):
        return "⚠️ Only the owner can replace or remove a file."
    await attachments_remove(node["id"])
    SETTINGS.content_items["attachments"][:] = [
        a for a in SETTINGS.content_items["attachments"] if a["node_id"] != node["id"]
    ]
    await send_notification_turbine_tech_assist(
        user, "content_edited", where(node["id"]), message="File removed"
    )
    return f"✅ File removed · {where(node['id'])}"
