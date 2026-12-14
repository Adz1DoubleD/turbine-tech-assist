"""Notifications on the website about changes, for everyone who chose them. The
first line of each is its title."""

from typing import Any
from urllib.parse import quote

import sentry_sdk

from turbine_tech_assist.db import notes_add
from turbine_tech_assist.helpers import is_test_mode
from turbine_tech_assist.push import push_note


async def send_notification_turbine_tech_assist(
    user: Any,
    action: str,
    code: str | None = None,
    advice: str | None = None,
    parts: str | None = None,
    message: str | None = None,
    undo: Any = None,
    was: Any = None,
    path: str = "",
) -> None:
    """Tell everyone who chose to hear about this kind of change (action is the
    kind and the verb: code_added, part_edited, content_deleted…), except the
    person who made it. The owner's notification can undo it."""
    name = user.full_name if user else None

    match action:
        case (
            "code_added"
            | "code_edited"
            | "code_deleted"
            | "part_added"
            | "part_edited"
            | "part_deleted"
            | "task_list_added"
            | "task_list_deleted"
        ):
            kind, verb = action.rsplit("_", 1)
            if kind == "code":
                text = f"Fault code {verb}: {code}\n"
                if advice:
                    text += f"\nAdvice:\n{advice}\n"
                if parts:
                    text += f"\nParts:\n{parts}\n"
                page = f"codes?q={quote(str(code))}"
            elif kind == "task_list":
                text = f"Task list {verb}: {code} {advice}\n"
                page = f"task-lists?q={quote(str(code))}"
            else:
                text = f"Spare part {verb}: {code}\n"
                if advice:
                    text += f"\nDescription: {advice}"
                if message:
                    text += f"\nChange: {message}"
                text += "\n"
                page = f"parts?q={quote(str(code))}"
            path = path or ("" if verb == "deleted" else page)
            text += f"\nBy: {name}"

        case "content_added" | "content_edited" | "content_deleted":
            verb = action.split("_")[1]
            text = f"Library item {verb}: {code}\n"
            if message:
                text += f"\nChange: {message}\n"
            text += f"\nBy: {name}"

        case _:
            raise ValueError(f"Unknown notification action: {action}")

    try:
        if undo and was:
            text += f"\n\nWas:\n{was[:1500]}"
        await push_note(
            await notes_add(
                action.rsplit("_", 1)[1],
                text,
                path,
                undo.split(":", 2)[2] if undo else None,
                by_id=user.id if user and not is_test_mode() else None,
            )
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)
