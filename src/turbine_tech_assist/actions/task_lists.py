"""Adding and removing task lists, one at a time."""

import re
from typing import Any

from ..db import delete_entry, task_list_add
from ..helpers import is_owner
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from .deletes import request_delete


def check_task_list(number: str, name: str) -> tuple[int | None, str]:
    """Check a new task list before asking "are you sure?". Returns its number and
    tidied name, or None and why it can't be added. A number that's already
    used is refused, never overwritten."""
    task_lists = SETTINGS.content.TASK_LISTS
    number, name = number.strip(), " ".join(name.split())
    if not re.fullmatch(r"\d{1,4}", number) or int(number) == 0:
        return None, "⚠️ The task list number must be a number from 1 to 9999."
    if int(number) in task_lists:
        return None, f"⚠️ {int(number)} is already used: {task_lists[int(number)]}"
    if not name or len(name) > 160:
        return None, "⚠️ The name can't be blank or over 160 characters."
    return int(number), name


async def add_task_list(user: Any, number: str, name: str) -> tuple[bool, str]:
    """Add a task list once it's confirmed, checking it again first. Returns whether
    it was added and what to tell the person."""
    checked, name = check_task_list(number, name)
    if checked is None:
        return False, name
    if not await task_list_add(checked, name):
        return False, f"⚠️ {checked} is already used."
    SETTINGS.content.TASK_LISTS = dict(
        sorted({**SETTINGS.content.TASK_LISTS, checked: name}.items())
    )
    await send_notification_turbine_tech_assist(
        user, "task_list_added", str(checked), name
    )
    return True, f"✅ Task list added: {checked} {name}"


async def remove_task_list(bot_data: dict, user: Any, number: int) -> str:
    """Delete a task list if the owner asks, or ask the owner for anyone else."""
    name = SETTINGS.content.TASK_LISTS.get(number)
    if name is None:
        return "⚠️ That task list isn't there any more."
    if not is_owner(user.id):
        return await request_delete(
            bot_data, user, "task_list", number, f"{number} {name}"
        )
    if not await delete_entry("task_lists", "number", number):
        return "⚠️ Task list not found in the database."
    SETTINGS.content.TASK_LISTS.pop(number, None)
    await send_notification_turbine_tech_assist(
        user, "task_list_deleted", str(number), name
    )
    return f"✅ Task list {number} removed."
