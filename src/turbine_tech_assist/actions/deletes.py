"""Deleting things: the owner deletes straight away, anyone else asks the owner."""

from types import SimpleNamespace
from typing import Any

from ..db import (
    content_delete,
    delete_entry,
    delete_request_add,
    delete_request_remove,
    vessel_remove,
)
from ..mail import email_alert
from ..notify import send_notification_turbine_tech_assist
from ..store import DATA
from . import actor_name
from .users import tell_user

KINDS = {
    "code": "code",
    "part": "part",
    "content": "Library item",
    "task_list": "task list",
    "vessel": "vessel",
}


async def request_delete(user: Any, kind: str, target: str | int, label: str) -> str:
    """Ask the owner by email to delete something; they decide on the Requests
    page. Returns what to tell the person who asked."""
    name = actor_name(user)
    request_id = await delete_request_add(kind, target, label, user.id, name)
    if not request_id:
        return "⏳ The owner has already been asked to delete that."

    DATA.delete_requests[request_id] = {
        "id": request_id,
        "kind": kind,
        "target": str(target),
        "label": label,
        "user_id": user.id,
        "name": name,
    }
    await email_alert(
        f"Delete request: {label}\n\n{name} wants to delete the {KINDS[kind]}: "
        f"{label}\n\nApprove or keep it on the Admin page.",
        path="admin",
        owner_only=True,
    )
    return "🗑 Sent to the owner to approve. It stays until they do."


async def decide_delete(request_id: int, approve: bool) -> str:
    """The owner's answer to a delete request: delete it or keep it, and tell the
    person who asked. Returns what to tell the owner."""
    request = DATA.delete_requests.pop(request_id, None)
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
        DATA.codes.pop(request["target"], None)
        if done:
            await send_notification_turbine_tech_assist(
                requester, "code_deleted", request["target"]
            )
    elif request["kind"] == "part":
        parts = DATA.parts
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
        name = DATA.task_lists.pop(number, None)
        done = await delete_entry("task_lists", "number", number)
        if done and name:
            await send_notification_turbine_tech_assist(
                requester, "task_list_deleted", str(number), name
            )
    elif request["kind"] == "vessel":
        vessels = DATA.vessels
        done = await vessel_remove(int(request["target"]))
        DATA.vessels = [v for v in vessels if str(v["id"]) != request["target"]]
    elif request["kind"] == "content" and DATA.content_loaded:
        nodes = DATA.content
        node = next((n for n in nodes if str(n["id"]) == request["target"]), None)
        if node and not any(n["parent_id"] == node["id"] for n in nodes):
            done = await content_delete(node["id"])
            nodes.remove(node)
            DATA.attachments[:] = [
                a for a in DATA.attachments if a["node_id"] != node["id"]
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
