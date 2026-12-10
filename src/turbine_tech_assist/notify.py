"""Alerts about changes, new users and feedback, and news for one person, by email.
The first line of each alert is the email's subject."""

from typing import Any
from urllib.parse import quote

from turbine_tech_assist.helpers import is_test_mode
from turbine_tech_assist.mail import email_alert
from turbine_tech_assist.settings import SETTINGS


async def send_notification_turbine_tech_assist(
    user: Any = None,
    action: str = "new_user",
    code: str | None = None,
    advice: str | None = None,
    parts: str | None = None,
    message: str | None = None,
    target_id: int | None = None,
    undo: Any = None,
    was: Any = None,
    path: str = "",
) -> None:
    name = user.full_name if user else None

    match action:
        case "new_user":
            text = f"New user: {name}"
            path = "admin"

        case "admin_revoked":
            text = f"Your {SETTINGS.name} admin access has been removed"

        case "access_revoked":
            text = f"Your {SETTINGS.name} access has been removed"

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

        case "feedback":
            text = f"Feedback from {name}\n\n{message}"

        case _:
            raise ValueError(f"Unknown notification action: {action}")

    if target_id:
        await email_alert(text, user_id=target_id)
        return
    if undo and was:
        text += f"\n\nWas:\n{was[:1500]}"
    await email_alert(
        text,
        path=path,
        owner_only=action == "new_user",
        skip=user.id if user and not is_test_mode() else None,
        undo=undo.split(":", 2)[2] if undo else None,
        verb=next(
            (v for v in ("added", "edited", "deleted") if action.endswith(v)), None
        ),
    )
