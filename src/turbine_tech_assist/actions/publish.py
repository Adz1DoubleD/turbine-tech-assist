"""Putting an approved submission live: a new entry (a whole folder or page
with what's in it, or a file on a live page), or an edit. Each is checked
again first, as something live may have taken its place meanwhile."""

from typing import Any

from ..db import attachments_remove, pending_set, status_set
from ..helpers import page_path
from ..store import DATA
from . import approvals
from .codes import change_code
from .content import change_item, find_node, title_problem
from .parts import change_part
from .task_lists import change_task_list, keep


def live_copy(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k != "kind"}


async def publish(
    admin: Any, sender: Any, submission: dict[str, Any]
) -> tuple[str | None, str]:
    """Put an approved submission live. Returns why it couldn't be (or None),
    and the page the sender's notification opens."""
    kind, row = submission["kind"], submission["row"]
    if submission["what"] == "new":
        if kind == "code":
            if any(
                str(c).casefold() == str(row["code"]).casefold() for c in DATA.codes
            ):
                return (
                    f"⚠️ Fault code {row['code']} already exists. Decline this one.",
                    "",
                )
            await status_set("code", [row["id"]], "live")
            DATA.codes[row["code"]] = live_copy(row)
        elif kind == "part":
            if any(p["part_no"] == row["part_no"] for p in DATA.parts):
                return f"⚠️ {row['part_no']} already exists. Decline this one.", ""
            await status_set("part", [row["id"]], "live")
            DATA.parts.append(live_copy(row))
        elif kind == "task_list":
            if row["number"] in DATA.task_lists:
                return (
                    f"⚠️ Task list {row['number']} already exists. Decline this one.",
                    "",
                )
            await status_set("task_list", [row["number"]], "live")
            keep(live_copy(row))
        elif kind == "file":
            page = find_node(row["node_id"])
            if not page:
                return "⚠️ That page isn't there any more. Decline this one.", ""
            await attachments_remove(page["id"])
            DATA.attachments[:] = [
                a for a in DATA.attachments if a["node_id"] != page["id"]
            ]
            await status_set("file", [row["id"]], "saved")
            DATA.attachments.append({**live_copy(row), "status": "saved"})
        else:
            if row["parent_id"] is not None and not find_node(row["parent_id"]):
                return (
                    "⚠️ The folder it was in isn't there any more. Decline this one.",
                    "",
                )
            clash = title_problem(row["parent_id"], row["title"], row["id"])
            if clash and clash.startswith("A library page called"):
                return f"⚠️ {clash} Decline this one, or rename it first.", ""
            nodes = [r for r in submission["rows"] if r["kind"] == "library"]
            files = [r for r in submission["rows"] if r["kind"] == "file"]
            await status_set("library", [n["id"] for n in nodes], "live")
            await status_set("file", [f["id"] for f in files], "saved")
            DATA.content += [live_copy(n) for n in reversed(nodes)]
            DATA.attachments += [{**live_copy(f), "status": "saved"} for f in files]
        DATA.waiting[:] = [
            w for w in DATA.waiting if not any(w is r for r in submission["rows"])
        ]
    else:
        values = row["pending"]["values"]
        if kind == "code":
            done, message = await change_code(
                sender, row, values["advice"], values["parts"], approved=True
            )
        elif kind == "part":
            done, message = await change_part(sender, row, values, approved=True)
        elif kind == "task_list":
            done, message = await change_task_list(
                sender, row, values["name"], approved=True
            )
        else:
            done, message = await change_item(sender, row, values, approved=True)
        if not done and not message.startswith("ℹ️"):
            return message, ""
        row["pending"] = None
        await pending_set(kind, approvals.key_of(kind, row), None)
    if kind == "code":
        return None, page_path("codes", row)
    if kind == "part":
        return None, f"parts?q={row['part_no']}"
    if kind == "task_list":
        return None, f"task-lists?q={row['number']}"
    node = find_node(row["node_id"] if kind == "file" else row["id"])
    return None, page_path("library", node) if node else "library"
