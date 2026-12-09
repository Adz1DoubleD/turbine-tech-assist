"""Handles the replies the Turbine Tech Assist asks users to type."""

from telegram import Update
from telegram.ext import ContextTypes

from .blocks import codes, feedback, parts, task_lists, wtg
from .blocks.admin import broadcast as admin_broadcast
from .blocks.admin import codes as admin_codes
from .blocks.admin import content as admin_content
from .blocks.admin import parts as admin_parts
from .blocks.admin import users as admin_users


async def handle_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle a typed reply the Turbine Tech Assist asked for, such as a search."""
    assert context.user_data is not None
    text = (update.message.text or "").strip()
    user_data = context.user_data
    assert user_data is not None
    state = user_data.get("state", "")
    admin = context.user_data.get(
        "is_admin", not context.bot_data.get("is_turbine_tech_assist")
    )

    try:
        await update.message.delete()
    except Exception:
        pass

    if admin and state.startswith("turbine:code_add:"):
        await admin_codes.handle_code_add(update, context, text, state)
        return

    if admin and state.startswith("turbine:part_add:"):
        await admin_parts.handle_part_add(update, context, text, state)
        return

    if admin and state.startswith("turbine:part_await_edit:"):
        await admin_parts.handle_part_edit(update, context, text, state)
        return

    if admin and state.startswith("turbine:code_await_edit:"):
        field = state.split(":")[2]
        context.user_data["code_edit_buffer"][field] = text
        context.user_data["state"] = None

        await admin_codes.handle_code_edit(
            context,
            update.effective_chat.id,
            context.user_data.get("last_msg_id"),
            updated=True,
        )

    elif state == "turbine:code_search":
        await codes.handle_search(update, context, text)

    elif state == "turbine:wtg_search":
        await wtg.handle_search(update, context, text)

    elif state == "turbine:task_list_search":
        await task_lists.handle_search(update, context, text)

    elif admin and state == "turbine:task_list_add":
        await task_lists.handle_add(update, context, text)

    elif admin and state == "turbine:task_list_delete":
        await task_lists.handle_delete(update, context, text)

    elif state == "turbine:parts_search":
        await parts.handle_search(update, context, text)

    elif state == "turbine:feedback":
        await feedback.handle_text(update, context, text)

    elif admin and state.startswith("turbine:content_"):
        await admin_content.handle_text(update, context, text)

    elif admin and state == "turbine:user_search":
        await admin_users.handle_user_search(update, context, text)

    elif state == "turbine:broadcast":
        await admin_broadcast.handle_broadcast(update, context, text)
        return
