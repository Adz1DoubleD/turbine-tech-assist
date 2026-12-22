"""Adding, renaming and removing task lists, one at a time. Admins do it
straight away; a user's change waits for an admin (approvals)."""

import re
from typing import Any

from ..db import delete_entry, task_list_add, task_list_update, waiting_update
from ..store import DATA
from . import approvals, local_now


def clean_name(name: str) -> tuple[str, str | None]:
    """A task list name tidied, and why it can't be used, or None."""
    name = " ".join(name.split())
    if not name or len(name) > 160:
        return name, "⚠️ The name can't be blank or over 160 characters."
    return name, None


def check_task_list(number: str, name: str) -> tuple[int | None, str]:
    """Check a new task list before asking "are you sure?". Returns its number and
    tidied name, or None and why it can't be added. A number that's already
    used, or waiting, is refused, never overwritten."""
    number = number.strip()
    if not re.fullmatch(r"\d{1,4}", number) or int(number) == 0:
        return None, "⚠️ The task list number must be a number from 1 to 9999."
    if int(number) in DATA.task_lists:
        return None, f"⚠️ {int(number)} is already used: {DATA.task_lists[int(number)]}"
    if any(
        w["kind"] == "task_list" and w["number"] == int(number) for w in DATA.waiting
    ):
        return None, f"⏳ {int(number)} is already waiting for approval."
    name, problem = clean_name(name)
    if problem:
        return None, problem
    return int(number), name


def keep(row: dict[str, Any]) -> None:
    """Put a live task list into the loaded data, in number order."""
    DATA.task_list_info[row["number"]] = row
    DATA.task_lists = dict(
        sorted({**DATA.task_lists, row["number"]: row["name"]}.items())
    )


async def add_task_list(user: Any, number: str, name: str) -> tuple[bool, str]:
    """Add a task list once it's confirmed, checking it again first: live for an
    admin, waiting for anyone else. Returns whether it was added and what to
    tell the person."""
    checked, name = check_task_list(number, name)
    if checked is None:
        return False, name
    admin = approvals.is_admin(user.id)
    problem = None if admin else approvals.full(user.id)
    if problem:
        return False, problem
    if not await task_list_add(checked, name, user.id, "live" if admin else "waiting"):
        return False, f"⚠️ {checked} is already used."
    row = {
        "number": checked,
        "name": name,
        "added_by": user.id,
        "added_at": local_now(),
        "edits": [],
        "pending": None,
    }
    if not admin:
        return True, await approvals.submitted(user, "task_list", row)
    keep(row)
    return True, f"✅ Task list added: {checked} {name}"


async def change_task_list(
    user: Any, row: dict[str, Any], name: str, approved: bool = False
) -> tuple[bool, str]:
    """Rename a task list as one edit. A sender renames their own waiting one in
    place; a user's edit of a live one waits for an admin unless it's being
    approved now."""
    name, problem = clean_name(name)
    if problem:
        return False, problem
    if name == row["name"]:
        return False, "ℹ️ No change."
    if row.get("kind") == "task_list":
        await waiting_update("task_list", row["number"], {"name": name})
        row["name"] = name
        return True, "✅ Saved. It's still waiting for approval."
    if not approved and not approvals.is_admin(user.id):
        message = await approvals.propose(user, "task_list", row, {"name": name})
        return message.startswith("⏳"), message
    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    old = row["name"]
    await task_list_update(row["number"], name, user.id, edited_at, old)
    row["name"] = name
    row["edits"] = (row.get("edits") or []) + [
        {"by": user.id, "at": edited_at, "changes": {"name": [old, name]}}
    ]
    keep(row)
    if not approved:
        await approvals.drop_change(
            "task_list", row, "The entry changed since you edited it."
        )
    return True, "✅ Saved"


async def remove_task_list(user: Any, row: dict[str, Any]) -> str:
    """Delete a task list. Only admins can."""
    number = row["number"]
    if not approvals.is_admin(user.id):
        return "⚠️ Only admins can remove things."
    if not await delete_entry("task_lists", "number", number):
        return "⚠️ Task list not found in the database."
    DATA.task_lists.pop(number, None)
    DATA.task_list_info.pop(number, None)
    await approvals.drop_change("task_list", row, "The entry was removed.")
    return f"✅ Task list {number} removed."
