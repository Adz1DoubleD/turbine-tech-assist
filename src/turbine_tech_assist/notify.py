"""Alerts about changes, new users and feedback, and news for one person, by email."""

from typing import Any

from turbine_tech_assist.helpers import escape_markdown, is_test_mode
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
) -> None:
    name = (
        escape_markdown(f"@{user.username}" if user.username else user.full_name)
        if user
        else None
    )

    match action:
        case "new_user":
            text = f"🚨 *New {SETTINGS.name} User*\n\n• {name}"

        case "admin_revoked":
            text = f"🛡️ *{SETTINGS.name} Update*\n\nYour admin access has been removed."

        case "access_revoked":
            text = f"🔒 *{SETTINGS.name} Update*\n\nYour access has been removed."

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
                text = (
                    f"📝 *{SETTINGS.name} Code {verb.capitalize()}*\n\n"
                    f"• Code: {escape_markdown(code)}\n\n"
                )
                if advice:
                    text += f"• Advice:\n{escape_markdown(advice)}\n\n"
                if parts:
                    text += f"• Parts:\n{escape_markdown(parts)}\n\n"
            elif kind == "task_list":
                text = (
                    f"🧰 *Task List {verb.capitalize()}*\n\n"
                    f"• Task list: `{code}` {escape_markdown(advice)}\n\n"
                )
            else:
                text = (
                    f"🔩 *Spare Part {verb.capitalize()}*\n\n"
                    f"• {escape_markdown(SETTINGS.part_no_label)}: `{code}`\n"
                )
                if advice:
                    text += f"• Description: {escape_markdown(advice)}\n"
                if message:
                    text += f"• Change: {escape_markdown(message)}\n"
                text += "\n"
            text += f"• By: {name}"

        case "content_added" | "content_edited" | "content_deleted":
            verb = action.split("_")[1]
            text = (
                f"📚 *Content {verb.capitalize()}*\n\n• Item: {escape_markdown(code)}\n"
            )
            if message:
                text += f"• Change: {escape_markdown(message)}\n"
            text += f"\n• By: {name}"

        case "feedback":
            text = f"💬 *Feedback*\n\n{escape_markdown(message)}\n\n• From: {name}"

        case _:
            raise ValueError(f"Unknown notification action: {action}")

    if target_id:
        await email_alert(text, user_id=target_id)
        return
    if undo and was:
        text += f"\n\n• Was:\n{escape_markdown(was[:1500])}"
    await email_alert(
        text,
        owner_only=action == "new_user",
        skip=user.id if user and not is_test_mode() else None,
        undo=undo.split(":", 2)[2] if undo else None,
        verb=next(
            (v for v in ("added", "edited", "deleted") if action.endswith(v)), None
        ),
    )
