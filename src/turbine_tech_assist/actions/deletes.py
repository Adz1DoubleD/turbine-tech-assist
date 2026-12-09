"""Deleting things: the owner deletes straight away, anyone else asks the owner."""

from types import SimpleNamespace
from typing import Any

import sentry_sdk
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

import turbine_tech_assist

from ..db import (
    content_delete,
    delete_entry,
    delete_request_add,
    delete_request_remove,
)
from ..helpers import escape_markdown
from ..mail import email_alert
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from . import actor_name
from .users import tell_user

KINDS = {
    "code": "code",
    "part": "part",
    "content": "content item",
    "task_list": "task list",
}


async def request_delete(
    bot_data: dict, user: Any, kind: str, target: str | int, label: str
) -> str:
    """Ask the owner to delete something, with Delete and Keep buttons in the
    alerts chat. Returns what to tell the person who asked."""
    name = actor_name(user)
    request_id = await delete_request_add(kind, target, label, user.id, name)
    if not request_id:
        return "⏳ The owner has already been asked to delete that."

    bot_data.setdefault("pending_delete_requests", {})[request_id] = {
        "id": request_id,
        "kind": kind,
        "target": str(target),
        "label": label,
        "user_id": user.id,
        "name": name,
    }
    await email_alert(
        f"🗑 *Delete request*\n\n{name} wants to delete the {KINDS[kind]}: {label}",
        path="requests",
        owner_only=True,
    )
    try:
        await turbine_tech_assist.application.bot.send_message(
            SETTINGS.alerts_chat_id,
            f"🗑 *Delete request*\n\n{escape_markdown(name)} wants to delete the "
            f"{KINDS[kind]}: {escape_markdown(label)}",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "✅ Delete",
                            callback_data=f"turbine:delreq:yes:{request_id}",
                        ),
                        InlineKeyboardButton(
                            "❌ Keep",
                            callback_data=f"turbine:delreq:no:{request_id}",
                        ),
                    ]
                ]
            ),
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)
    return "🗑 Sent to the owner to approve. It stays until they do."


async def decide_delete(bot_data: dict, request_id: int, approve: bool) -> str:
    """The owner's answer to a delete request: delete it or keep it, and tell the
    person who asked. Returns what to tell the owner."""
    request = bot_data.setdefault("pending_delete_requests", {}).pop(request_id, None)
    if request is None:
        return "ℹ️ That request has already been dealt with."
    await delete_request_remove(request["id"])
    kind, label = KINDS[request["kind"]], request["label"]
    if not approve:
        await tell_user(
            request["user_id"],
            f"❌ The owner kept the {kind} you asked to delete: {label}",
        )
        return f"❌ Kept the {kind}: {label}"

    requester = SimpleNamespace(
        id=request["user_id"], username=None, full_name=request["name"]
    )
    done = False
    if request["kind"] == "code":
        done = await delete_entry("codes", "code", request["target"])
        bot_data.get("codes", {}).pop(request["target"], None)
        if done:
            await send_notification_turbine_tech_assist(
                requester, "code_deleted", request["target"]
            )
    elif request["kind"] == "part":
        parts = bot_data.get("parts", [])
        part = next((p for p in parts if str(p.get("id")) == request["target"]), None)
        done = await delete_entry("parts", "id", int(request["target"]))
        if part:
            parts.remove(part)
        if done and part:
            await send_notification_turbine_tech_assist(
                requester, "part_deleted", part["part_no"], part["description"]
            )
    elif request["kind"] == "task_list":
        number = int(request["target"])
        name = SETTINGS.content.TASK_LISTS.pop(number, None)
        done = await delete_entry("task_lists", "number", number)
        if done and name:
            await send_notification_turbine_tech_assist(
                requester, "task_list_deleted", str(number), name
            )
    elif request["kind"] == "content" and SETTINGS.content_items is not None:
        nodes = SETTINGS.content_items["nodes"]
        node = next((n for n in nodes if str(n["id"]) == request["target"]), None)
        if node and not any(n["parent_id"] == node["id"] for n in nodes):
            done = await content_delete(node["id"])
            nodes.remove(node)
            SETTINGS.content_items["attachments"][:] = [
                a
                for a in SETTINGS.content_items["attachments"]
                if a["node_id"] != node["id"]
            ]
            await send_notification_turbine_tech_assist(
                requester, "content_deleted", label
            )
        elif node:
            label += " (it has items in it now, so it was kept)"
    await tell_user(
        request["user_id"],
        f"✅ The owner deleted the {kind} you asked about: {label}"
        if done
        else f"ℹ️ The {kind} you asked to delete wasn't deleted: {label}",
    )
    return f"✅ Deleted the {kind}: {label}" if done else f"ℹ️ Not deleted: {label}"
