"""Library pages and folders, and the photo or PDF attached to a page. Admins
change them straight away; a user's change waits for an admin (approvals). A
user can keep building inside their own waiting folder, and it all stays one
submission."""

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
    waiting_update,
)
from ..helpers import library_order, page_path
from ..settings import SETTINGS
from ..storage import r2
from ..store import DATA
from . import approvals, local_now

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
    """A live content item's place, such as "Service › Oils", or "Library"."""
    nodes = {n["id"]: n for n in DATA.content}
    names: list[str] = []
    while node_id in nodes:
        names.insert(0, nodes[node_id]["title"])
        node_id = nodes[node_id]["parent_id"]
    return " › ".join(names) or "Library"


def folder_places(
    skip: set[int] | None = None, user_id: Any = None
) -> list[tuple[int, str]]:
    """Every folder something can go in, as its id and place such as
    "Service › Oils", in library order, leaving out the ids in skip. With
    user_id, that person's own waiting folders are in it too."""
    every = approvals.nodes(user_id) if user_id is not None else approvals.nodes(0)
    return sorted(
        (
            (n["id"], approvals.place(n["id"], user_id))
            for n in every.values()
            if n["type"] == "folder" and n["id"] not in (skip or set())
        ),
        key=lambda p: [library_order(s) for s in p[1].split(" › ")],
    )


def find_node(node_id: int | str | None) -> dict[str, Any] | None:
    """The live content item with this id, if there is one."""
    return next(
        (n for n in DATA.content if str(n["id"]) == str(node_id)),
        None,
    )


def has_file(node_id: int) -> bool:
    """Whether a live page has a photo or PDF attached."""
    return any(a["node_id"] == node_id for a in DATA.attachments)


def waiting_file(node_id: int) -> dict[str, Any] | None:
    """A file waiting for approval on this page, if there is one."""
    return next(
        (w for w in DATA.waiting if w["kind"] == "file" and w["node_id"] == node_id),
        None,
    )


def title_problem(
    parent: int | None, title: str, node_id: int | None = None
) -> str | None:
    """Why a title can't be used in a folder, or None if it can. A page's
    address ends with its title in words, so no two in the same folder can
    share those words, waiting ones included, and the site's own words (new,
    edit, remove) are kept."""
    wanted = page_path("library", {"title": title, "parent_id": parent})
    words = wanted.rsplit("/", 1)[1]
    clash = next(
        (
            n
            for n in [
                *DATA.content,
                *(w for w in DATA.waiting if w["kind"] == "library"),
            ]
            if n["id"] != node_id
            and n["parent_id"] == parent
            and page_path("library", {"title": n["title"], "parent_id": parent})
            == wanted
        ),
        None,
    )
    if not 0 < len(title) <= MAX_TITLE:
        return f"Keep the title between 1 and {MAX_TITLE} characters."
    if words in ("", "new", "edit", "remove"):
        return "Choose a title with other words in it."
    if clash and clash.get("kind"):
        return f"A page called {clash['title']} is waiting for approval in this folder."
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
    """Add a page or folder, with a file if given: live for an admin, waiting
    for anyone else. Returns the new item, or None and why it wasn't added."""
    if not DATA.content_loaded:
        return None, "⚠️ The content didn't load, so it can't be changed."
    title = title.strip()
    body = tidy_text(body or "")
    admin = approvals.is_admin(user.id)
    live = find_node(parent)
    waiting = approvals.new("library", parent)
    async with SAVING:
        problem = (
            None
            if parent is None
            or (live and live["type"] == "folder")
            or (
                not live
                and waiting
                and waiting["type"] == "folder"
                and waiting["added_by"] == user.id
                and not admin
            )
            else "⚠️ Pick a folder."
        ) or title_problem(parent, title)
        if not problem and kind == "page" and len(body or "") > MAX_BODY:
            problem = f"Keep the text to {MAX_BODY} characters. It's {len(body or '')}."
        if not problem and not admin and not approvals.new("library", parent):
            problem = approvals.full(user.id)
        if problem:
            return None, problem if problem.startswith("⚠️") else f"⚠️ {problem}"
        node = await content_add(
            parent,
            kind,
            title,
            body if kind == "page" else None,
            user.id,
            "live" if admin else "waiting",
        )
        node["pending"] = None
        if admin:
            DATA.content.append(node)
    if not admin:
        message = await approvals.submitted(user, "library", node)
        if file:
            await attach(user, node, file, waiting=True)
        return node, message
    if file:
        await attach(user, node, file)
    return node, f"✅ Added · {where(node['id'])}"


async def change_item(
    user: Any, node: dict[str, Any], typed: dict[str, Any], approved: bool = False
) -> tuple[bool, str]:
    """Change an item's title, a page's text, or move it (parent_id, None for
    the homepage), as one edit per field. A sender changes their own waiting
    item in place; a user's edit of a live one waits for an admin as one
    submission, unless it's being approved now."""
    values = {
        f: (v.strip() if f == "title" else tidy_text(v) if f == "body" else v)
        for f, v in typed.items()
        if f in ("title", "body", "parent_id")
    }
    values = {f: v for f, v in values.items() if (node.get(f) or "") != (v or "")}
    if not values:
        return False, "ℹ️ No change."
    nodes = {n["id"]: n for n in DATA.content}
    parent = values.get("parent_id", node["parent_id"])
    above = parent if "parent_id" in values else None
    while above in nodes and above != node["id"]:
        above = nodes[above]["parent_id"]
    async with SAVING:
        if "parent_id" in values and parent is not None:
            if (nodes.get(parent) or {}).get("type") != "folder":
                return False, "⚠️ Pick a folder to move it to."
            if above == node["id"]:
                return False, "⚠️ A folder can't go inside itself."
        if "body" in values and len(values["body"]) > MAX_BODY:
            return (
                False,
                f"⚠️ Keep the text to {MAX_BODY} characters. "
                f"It's {len(values['body'])}.",
            )
        problem = (
            title_problem(parent, values.get("title", node["title"]), node["id"])
            if "title" in values or "parent_id" in values
            else None
        )
        if problem:
            return False, f"⚠️ {problem}"
        if node.get("kind") == "library":
            await waiting_update("library", node["id"], values)
            node.update(values)
            return True, "✅ Saved. It's still waiting for approval."
        if not approved and not approvals.is_admin(user.id):
            message = await approvals.propose(user, "library", node, values)
            return message.startswith("⏳"), message
        edited_at = local_now().strftime("%Y-%m-%d %H:%M")
        for field, value in values.items():
            old = node[field]
            await content_update(node["id"], field, value, user.id, edited_at, old)
            node[field] = value
            node["edits"] = (node.get("edits") or []) + [
                {"by": user.id, "at": edited_at, "changes": {field: [old, value]}}
            ]
    if not approved:
        await approvals.drop_change(
            "library", node, "The entry changed since you edited it."
        )
    return True, f"✅ Saved · {where(node['id'])}"


async def remove_item(user: Any, node: dict[str, Any]) -> str:
    """Delete a live item. Only admins can. A folder has to be empty of live
    items first; anything waiting inside it is declined, and its sender told."""
    if not approvals.is_admin(user.id):
        return "⚠️ Only admins can remove things."
    if any(n["parent_id"] == node["id"] for n in DATA.content):
        return "⚠️ That folder has pages in it. Remove them first."
    label = where(node["id"])
    for inside in [
        s
        for s in approvals.queue()
        if s["what"] == "new"
        and s["row"].get("parent_id", s["row"].get("node_id")) == node["id"]
    ]:
        what = approvals.label(inside["kind"], inside["row"], inside["by"])
        await approvals.throw_away(inside)
        await approvals.tell_sender(
            inside["by"], f"Declined: {what}\n\nWhy: {label} was removed."
        )
    await approvals.drop_change("library", node, "The page was removed.")
    await content_delete(node["id"])
    DATA.content.remove(node)
    DATA.attachments[:] = [a for a in DATA.attachments if a["node_id"] != node["id"]]
    return f"✅ Removed · {label}"


async def attach(
    user: Any, node: dict[str, Any], file: dict[str, Any], waiting: bool = False
) -> dict[str, Any] | None:
    """Attach a file to a page: into R2 storage, or the files folder without R2.
    file has "type" ("photo" or "document") and its "data". A waiting file is
    kept for approval. None if it couldn't be saved anywhere."""
    folder, ext = FOLDERS[file["type"]]
    base = re.sub(r"\W+", "_", node["title"].lower()).strip("_") or "file"
    taken = {a["path"] for a in DATA.attachments} | {
        w["path"] for w in DATA.waiting if w["kind"] == "file"
    }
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
            await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
            await asyncio.to_thread(target.write_bytes, file["data"])
            stored = True
        except OSError as e:
            sentry_sdk.capture_exception(e)
    if not stored:
        return None

    attachment = await attachment_add(
        node["id"], file["type"], path, user.id, "waiting" if waiting else "saved"
    )
    if waiting:
        await approvals.submitted(user, "file", attachment)
    else:
        DATA.attachments.append(attachment)
    return attachment


async def set_file(user: Any, node: dict[str, Any], file: dict[str, Any]) -> str:
    """Add or replace a page's file: an admin straight away; anyone else's
    waits for approval, as part of their own waiting page or on its own."""
    admin = approvals.is_admin(user.id)
    earlier = waiting_file(node["id"])
    if node.get("kind") == "library" or not admin:
        if node.get("pending") and node["pending"].get("by") != user.id:
            return "⏳ A change to this is already waiting for approval."
        if earlier and earlier["added_by"] != user.id:
            return "⏳ A file for this page is already waiting for approval."
        if earlier:
            await approvals.throw_away({"rows": [earlier]})
        elif node.get("kind") != "library" and (problem := approvals.full(user.id)):
            return problem
        added = await attach(user, node, file, waiting=True)
        if added is None:
            return "⚠️ Couldn't save the file. Try again later."
        return (
            "✅ Saved. It's still waiting for approval."
            if node.get("kind") == "library"
            else "⏳ Sent for approval. Only you can see the file until an admin "
            "approves it."
        )
    if has_file(node["id"]):
        await attachments_remove(node["id"])
        DATA.attachments[:] = [
            a for a in DATA.attachments if a["node_id"] != node["id"]
        ]
    if await attach(user, node, file) is None:
        return "⚠️ Couldn't save the file. Try again later."
    return f"✅ Saved · {where(node['id'])}"


async def remove_file(user: Any, node: dict[str, Any]) -> str:
    """Take the file off a live page; its text stays. Only admins can."""
    if not approvals.is_admin(user.id):
        return "⚠️ Only admins can remove things."
    await attachments_remove(node["id"])
    DATA.attachments[:] = [a for a in DATA.attachments if a["node_id"] != node["id"]]
    return f"✅ File removed · {where(node['id'])}"
