"""Adding, editing and deleting spare parts."""

from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.helpers import escape_markdown, is_owner
from turbine_tech_assist.settings import SETTINGS

from ...actions.parts import (
    OPTIONAL_FIELDS,
    PART_FIELDS,
    add_part,
    change_part,
    clean_part_value,
    find_part,
    part_label,
    remove_part,
)
from ...helpers import user_is_admin
from . import handle_block


async def button_part_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query

    if not user_is_admin(context):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    await query.answer()

    context.user_data["state"] = "turbine:part_add:part_no"
    context.user_data["last_msg_id"] = query.message.message_id
    await query.edit_message_text(
        "🔩 *Add Spare Part*\n\n"
        f"Step 1: Enter the *{escape_markdown(SETTINGS.part_no_label)}*:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Back", callback_data="turbine:admin_panel")]]
        ),
    )


async def button_part_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query

    if not user_is_admin(context):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    part = find_part(context.bot_data, query.data.split(":")[-1])
    if not part:
        await query.answer(
            "❌ Part not found — it may have been removed.", show_alert=True
        )
        return

    await query.answer()
    context.user_data["state"] = None
    context.user_data["last_msg_id"] = query.message.message_id
    await _show_part(context, query.message.chat_id, query.message.message_id, part)


async def button_part_edit_field(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    assert context.user_data is not None
    query = update.callback_query

    if not user_is_admin(context):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    _, _, field, part_id = query.data.split(":")
    part = find_part(context.bot_data, part_id)
    if not part or field not in PART_FIELDS:
        await query.answer("❌ Part not found.", show_alert=True)
        return

    await query.answer()
    label, limit = part_label(field), PART_FIELDS[field][2]
    current = escape_markdown(part.get(field) or "") or "_None_"
    clear_hint = "\n_Send_ `-` _to clear it._" if field in OPTIONAL_FIELDS else ""

    context.user_data["state"] = f"turbine:part_await_edit:{field}:{part_id}"
    context.user_data["last_msg_id"] = query.message.message_id

    await query.edit_message_text(
        f"✏️ *Updating {escape_markdown(label)}*\n\n"
        f"*Current:* {current}\n\n"
        f"Enter the new {escape_markdown(label)} (max {limit} characters):"
        f"{clear_hint}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "🔙 Cancel", callback_data=f"turbine:part_edit:{part_id}"
                    )
                ]
            ]
        ),
    )


async def handle_part_add(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, state: str
) -> None:
    user_data = context.user_data
    assert user_data is not None
    parts = context.bot_data.setdefault("parts", [])

    if state == "turbine:part_add:part_no":
        part_no = clean_part_value("part_no", text)
        existing = [p for p in parts if p["part_no"] == part_no]

        if existing:
            user_data["state"] = None
            lines = "\n".join(
                f"• {escape_markdown(p['description'])}" for p in existing
            )
            edit = [
                InlineKeyboardButton(
                    f"✏️ Edit {p['part_no']}",
                    callback_data=f"turbine:part_edit:{p['id']}",
                )
                for p in existing
                if p.get("id")
            ]
            kb = [edit[i : i + 2] for i in range(0, len(edit), 2)]
            kb.append(
                [InlineKeyboardButton("🔙 Back", callback_data="turbine:admin_panel")]
            )

            await context.bot.edit_message_text(
                chat_id=update.effective_chat.id,
                message_id=user_data.get("last_msg_id"),
                text=f"⚠️ *Part `{part_no}` already exists!*\n\n{lines}",
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(kb),
            )
            return

        user_data["new_part"] = {"part_no": part_no}
        user_data["state"] = "turbine:part_add:description"

        await context.bot.edit_message_text(
            chat_id=update.effective_chat.id,
            message_id=user_data.get("last_msg_id"),
            text=f"✅ {escape_markdown(SETTINGS.part_no_label)}: `{part_no}`\n\n"
            "Step 2: Enter the *Description*:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back", callback_data="turbine:admin_panel")]]
            ),
        )
        return

    if state in (
        "turbine:part_add:description",
        "turbine:part_add:stock_no",
    ):
        if state.endswith("description"):
            user_data["new_part"]["description"] = text
            step, field = 3, "stock_no"
        else:
            user_data["new_part"]["stock_no"] = text
            step, field = 4, "location"
        user_data["state"] = f"turbine:part_add:{field}"
        label = getattr(SETTINGS, f"{field}_label")
        await context.bot.edit_message_text(
            chat_id=update.effective_chat.id,
            message_id=user_data.get("last_msg_id"),
            text=f"Step {step}: Enter the *{escape_markdown(label)}*, "
            "or `-` if there isn't one:",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back", callback_data="turbine:admin_panel")]]
            ),
        )
        return

    entry = user_data["new_part"]
    entry["location"] = text
    user_data["state"] = None
    await context.bot.edit_message_text(
        chat_id=update.effective_chat.id,
        message_id=user_data.get("last_msg_id"),
        text="⚠️ *Are you sure?*\n\n"
        f"Add `{entry['part_no']}` – {escape_markdown(entry['description'])}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "❌ No, Cancel", callback_data="turbine:admin_panel"
                    ),
                    InlineKeyboardButton(
                        "✅ Yes, Add", callback_data="turbine:part_add_yes"
                    ),
                ]
            ]
        ),
    )


async def button_part_add_yes(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    assert context.user_data is not None
    entry = context.user_data.pop("new_part", None)
    if entry is None:
        await handle_block(update, context)
        return
    _, status = await add_part(
        context.bot_data,
        update.effective_user,
        entry["part_no"],
        entry["description"],
        entry.get("stock_no", ""),
        entry.get("location", ""),
    )
    await handle_block(update, context, status=escape_markdown(status))


async def handle_part_edit(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, state: str
) -> None:
    user_data = context.user_data
    assert user_data is not None
    user_data["state"] = None
    _, _, field, raw_id = state.split(":")
    part_id = int(raw_id)

    part = find_part(context.bot_data, part_id)
    if not part:
        await handle_block(update, context, status="❌ Part not found.")
        return

    _, status = await change_part(
        context.bot_data, update.effective_user, part, {field: text}
    )
    await _show_part(
        context,
        update.effective_chat.id,
        user_data.get("last_msg_id"),
        part,
        escape_markdown(status),
    )


async def button_part_delete_confirm(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query

    if not user_is_admin(context):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    part_id = int(query.data.split(":")[-1])
    part = find_part(context.bot_data, part_id)
    if not part:
        await query.answer("Part not found.", show_alert=True)
        return

    owner = is_owner(query.from_user.id)
    await query.edit_message_text(
        f"⚠️ *Are you sure?*\n\nDelete `{part['part_no']}` – "
        f"{escape_markdown(part['description'])}"
        + ("" if owner else "\n\nThe owner has to approve it before it's removed."),
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "❌ No, Cancel",
                        callback_data=f"turbine:part_edit:{part_id}",
                    ),
                    InlineKeyboardButton(
                        "✅ Yes, Delete" if owner else "✅ Yes, Ask the Owner",
                        callback_data=f"turbine:part_delete:{part_id}",
                    ),
                ]
            ]
        ),
    )


async def button_part_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query

    if not user_is_admin(context):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    part = find_part(context.bot_data, query.data.split(":")[-1])
    status = (
        await remove_part(context.bot_data, query.from_user, part)
        if part
        else "⚠️ Part not found."
    )
    await handle_block(update, context, status=escape_markdown(status))


async def _show_part(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    msg_id: int | None,
    part: dict[str, Any],
    status: str | None = None,
) -> None:
    stock_no = f"`{part['stock_no']}`" if part.get("stock_no") else "_None_"
    location = escape_markdown(part["location"]) if part.get("location") else "_None_"
    text = (f"{status}\n\n" if status else "") + (
        f"🔩 *Edit Part*\n\n"
        f"*{escape_markdown(SETTINGS.part_no_label)}:* `{part['part_no']}`\n"
        f"*{escape_markdown(SETTINGS.stock_no_label)}:* {stock_no}\n"
        f"*{escape_markdown(SETTINGS.location_label)}:* {location}\n"
        f"*Description:* {escape_markdown(part['description'])}\n\n"
        f"Select a field to change:"
    )
    kb = [
        [
            InlineKeyboardButton(
                f"{icon} {part_label(field)}",
                callback_data=f"turbine:part_edit_field:{field}:{part['id']}",
            )
        ]
        for field, (icon, _, _) in PART_FIELDS.items()
    ]
    kb.append(
        [
            InlineKeyboardButton(
                "🗑 Remove",
                callback_data=f"turbine:part_confirm_del:{part['id']}",
            )
        ]
    )
    kb.append(
        [
            InlineKeyboardButton(
                "🔍 Search Parts", callback_data="turbine:parts_search"
            ),
            InlineKeyboardButton("🔙 Back", callback_data="turbine:home"),
        ]
    )
    await context.bot.edit_message_text(
        chat_id=chat_id,
        message_id=msg_id,
        text=text,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )
