"""Content pages and folders, and the photos and PDFs attached to pages."""

import base64
import io
import re
from pathlib import Path
from typing import Any

import httpx
import sentry_sdk
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

import turbine_tech_assist

from ..db import (
    attachment_add,
    attachment_status,
    attachments_remove,
    content_add,
    content_delete,
    content_update,
)
from ..helpers import escape_markdown, is_owner
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from ..storage import r2
from . import actor_name, local_now
from .deletes import request_delete

MAX_TITLE = 60
MAX_BODY = 3000
MAX_CAPTION = 1024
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


def body_limit(title: str, attached: bool) -> int:
    """How long a page's text can be: a caption's length when it has a file."""
    return MAX_CAPTION - len(f"*{title}*\n\n") if attached else MAX_BODY


def file_problem(
    kind: str | None, size: int, unique_id: str | None = None
) -> str | None:
    """Why a file can't be attached, or None if it can."""
    if kind not in FOLDERS:
        return "Only PDFs and photos can be added."
    if size > MAX_FILE_BYTES:
        return "That file is over 20 MB, which is too big for the bot."
    used = unique_id and next(
        (
            a
            for a in (SETTINGS.content_items or {}).get("attachments", [])
            if a.get("file_unique_id") == unique_id
        ),
        None,
    )
    if used:
        return f"That file is already on {where(used['node_id'])}."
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
    if (
        not problem
        and kind == "page"
        and len(body or "") > body_limit(title, bool(file))
    ):
        limit = body_limit(title, bool(file))
        problem = f"Keep the text to {limit} characters. It's {len(body or '')}."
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
        limit = body_limit(node["title"], has_file(node["id"]))
        problem = (
            f"Keep the text to {limit} characters. It's {len(value)}."
            if len(value) > limit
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


def _file_caption(node: dict[str, Any], path: str) -> str:
    if SETTINGS.r2_bucket:
        return f"📎 *File added*\n\nFor: {escape_markdown(where(node['id']))}"
    return (
        f"📎 *File to save*\n\nFor: {escape_markdown(where(node['id']))}\n"
        f"Save it in the files folder as:\n`{path}`"
    )


def _save_markup(attachment_id: int) -> InlineKeyboardMarkup:
    can_save = (SETTINGS.files_repo and SETTINGS.files_repo_token) or SETTINGS.files_dir
    return InlineKeyboardMarkup(
        (
            [
                [
                    InlineKeyboardButton(
                        "💾 Save to Repo"
                        if SETTINGS.files_repo and SETTINGS.files_repo_token
                        else "💾 Save to Files Folder",
                        callback_data=f"turbine:content_files:save:{attachment_id}",
                    )
                ]
            ]
            if can_save
            else []
        )
        + [[InlineKeyboardButton("❌ Close", callback_data="cancel")]]
    )


async def send_to_owner(attachment: dict[str, Any]) -> None:
    """Send a pending file to the alerts chat with a button to save it."""
    bot = turbine_tech_assist.application.bot
    send = bot.send_photo if attachment["type"] == "photo" else bot.send_document
    node = find_node(attachment["node_id"]) or {"id": attachment["node_id"]}
    try:
        await send(
            SETTINGS.alerts_chat_id,
            attachment["file_id"],
            caption=_file_caption(node, attachment["path"]),
            parse_mode="Markdown",
            reply_markup=_save_markup(attachment["id"]),
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)


async def attach(
    user: Any, node: dict[str, Any], file: dict[str, Any]
) -> dict[str, Any]:
    """Attach a file to a page: straight into R2 storage when it's set up, or else
    to the owner to save.

    file has "type" ("photo" or "document") and either Telegram's "file_id" and
    "file_unique_id", or the file's "data" when it was uploaded on the website.
    """
    folder, ext = FOLDERS[file["type"]]
    base = re.sub(r"\W+", "_", node["title"].lower()).strip("_") or "file"
    taken = {a["path"] for a in SETTINGS.content_items["attachments"]}
    path, n = f"{folder}/{base}.{ext}", 2
    while path in taken or (
        SETTINGS.files_dir and (Path(SETTINGS.files_dir) / path).exists()
    ):
        path, n = f"{folder}/{base}_{n}.{ext}", n + 1

    sent = None
    if "data" in file:
        bot = turbine_tech_assist.application.bot
        upload = io.BytesIO(file["data"])
        upload.name = Path(path).name
        sent = await (bot.send_photo if file["type"] == "photo" else bot.send_document)(
            SETTINGS.alerts_chat_id,
            upload,
            caption=_file_caption(node, path),
            parse_mode="Markdown",
        )
        media = sent.photo[-1] if file["type"] == "photo" else sent.document
        file = {
            **file,
            "file_id": media.file_id,
            "file_unique_id": media.file_unique_id,
        }

    stored = False
    if SETTINGS.r2_bucket:
        data = file.get("data")
        if data is None:
            try:
                data = bytes(
                    await (
                        await turbine_tech_assist.application.bot.get_file(
                            file["file_id"]
                        )
                    ).download_as_bytearray()
                )
            except Exception as e:
                sentry_sdk.capture_exception(e)
        stored = data is not None and (
            await r2(
                "PUT",
                path,
                bytes(data),
                "application/pdf" if file["type"] == "document" else "image/jpeg",
            )
            is not None
        )

    attachment = await attachment_add(
        node["id"], file["type"], file["file_id"], file["file_unique_id"], path, user.id
    )
    SETTINGS.content_items["attachments"].append(attachment)
    if stored:
        await attachment_status(attachment["id"], "saved")
        attachment["status"] = "saved"
    elif sent is None:
        await send_to_owner(attachment)
    else:
        try:
            await sent.edit_reply_markup(reply_markup=_save_markup(attachment["id"]))
        except Exception as e:
            sentry_sdk.capture_exception(e)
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


def pending_files() -> list[dict[str, Any]]:
    """Files added in the bot or on the website but not in the files folder yet."""
    return [
        a
        for a in (SETTINGS.content_items or {}).get("attachments", [])
        if a.get("status") in ("pending", "committed")
    ]


async def save_file(attachment: dict[str, Any]) -> str:
    """Save a pending file: commit it to the files repo when there is one, or
    write it to the files folder. Returns what happened."""
    if attachment["status"] != "pending":
        return "Already saved."
    repo = SETTINGS.files_repo and SETTINGS.files_repo_token
    if not (repo or SETTINGS.files_dir):
        return "There's nowhere set up to save files."
    bot = turbine_tech_assist.application.bot
    if not repo:
        target = Path(SETTINGS.files_dir) / attachment["path"]
        try:
            data = await (
                await bot.get_file(attachment["file_id"])
            ).download_as_bytearray()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(data))
        except Exception as e:
            sentry_sdk.capture_exception(e)
            return f"⚠️ Couldn't save {attachment['path']} in the files folder. Try again later."
        await attachment_status(attachment["id"], "saved")
        attachment["status"] = "saved"
        return f"💾 Saved {attachment['path']} in the files folder."

    try:
        folder = (
            Path(SETTINGS.files_dir)
            .resolve()
            .relative_to(Path.cwd().resolve())
            .as_posix()
        )
    except (TypeError, ValueError):
        return (
            f"⚠️ Couldn't save {attachment['path']} to the repo. The files folder isn't "
            "inside the folder the bot runs from, so its place in the repo can't be "
            "worked out."
        )
    status = None
    try:
        data = await (await bot.get_file(attachment["file_id"])).download_as_bytearray()
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.put(
                f"https://api.github.com/repos/{SETTINGS.files_repo}/contents/"
                + "/".join(
                    p for p in (folder, attachment["path"]) if p not in ("", ".")
                ),
                headers={
                    "Authorization": f"Bearer {SETTINGS.files_repo_token}",
                    "Accept": "application/vnd.github+json",
                },
                json={
                    "message": f"Add {attachment['path']} from the Turbine Tech Assist bot",
                    "content": base64.b64encode(bytes(data)).decode(),
                    "branch": SETTINGS.files_repo_branch or "main",
                },
            )
        status = response.status_code
    except Exception as e:
        sentry_sdk.capture_exception(e)
    if status in (200, 201):
        await attachment_status(attachment["id"], "committed")
        attachment["status"] = "committed"
        return (
            f"💾 Saved {attachment['path']} to the repo. It's in the files folder after "
            "the next deploy."
        )
    if status:
        sentry_sdk.capture_message(
            f"Turbine Tech Assist file save to repo failed: HTTP {status}",
            level="warning",
        )
    return f"⚠️ Couldn't save {attachment['path']} to the repo. " + {
        401: "The token isn't valid.",
        403: "The token can't write to that repo.",
        404: "The repo, folder or branch wasn't found.",
        409: "The branch changed while saving. Try again.",
        422: "A file with that name is already there.",
    }.get(status or 0, "Try again later.")
