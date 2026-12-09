"""Adding, editing and deleting fault codes."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.helpers import escape_markdown, is_owner

from ...actions.codes import add_code, change_code, remove_code
from ...helpers import user_is_admin
from . import handle_block


async def button_code_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query

    is_admin = user_is_admin(context)

    if not is_admin:
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    await query.answer()

    context.user_data["state"] = "turbine:code_add:code"
    context.user_data["last_msg_id"] = query.message.message_id
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 Back ", callback_data="turbine:admin_panel")]]
    )
    await query.edit_message_text(
        "➕ *Add New Fault Code*\n\nStep 1: Please enter the *Error Code*:",
        parse_mode="Markdown",
        reply_markup=kb,
    )


async def button_code_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str | None:
    query = update.callback_query

    is_admin = user_is_admin(context)

    if not is_admin:
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return None

    status = await remove_code(
        context.bot_data, query.from_user, query.data.split(":")[-1]
    )
    return escape_markdown(status)


async def button_code_delete_confirm(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query

    is_admin = user_is_admin(context)

    if not is_admin:
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    data = query.data
    await context.bot.send_chat_action(update.effective_chat.id, "typing")

    code_to_del = data.split(":")[-1]
    owner = is_owner(query.from_user.id)
    keyboard = [
        [
            InlineKeyboardButton("❌ No, Cancel", callback_data="turbine:home"),
            InlineKeyboardButton(
                "✅ Yes, Delete" if owner else "✅ Yes, Ask the Owner",
                callback_data=f"turbine:code_delete:{code_to_del}",
            ),
        ]
    ]
    await query.edit_message_text(
        f"⚠️ *Are you sure?*\n\nDelete `{code_to_del}`"
        + ("" if owner else "\n\nThe owner has to approve it before it's removed."),
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def button_code_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query

    is_admin = user_is_admin(context)

    if not is_admin:
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    data = query.data
    code_id = data.split(":")[-1]
    existing = context.bot_data.get("codes", {}).get(code_id)

    if not existing:
        await query.answer(
            "❌ Code not found — it may have been removed.", show_alert=True
        )
        return

    context.user_data["code_edit_buffer"] = existing.copy()
    context.user_data["last_msg_id"] = query.message.message_id

    await handle_code_edit(context, query.message.chat_id, query.message.message_id)


async def button_code_edit_field(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    assert context.user_data is not None
    query = update.callback_query

    is_admin = user_is_admin(context)

    if not is_admin:
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    data = query.data
    field = data.split(":")[2]
    context.user_data["state"] = f"turbine:code_await_edit:{field}"
    current_val = escape_markdown(context.user_data["code_edit_buffer"][field] or "")

    await query.edit_message_text(
        f"✏️ *Updating {field.capitalize()}*\n\n"
        f"*Current:* {current_val}\n\n"
        f"Please enter the new details: (Note: Data will be over written, please copy paste anything above if you want to keep it)",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Cancel", callback_data="turbine:home")]]
        ),
    )


async def button_code_edit_save(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> tuple[str, str] | None:
    query = update.callback_query

    is_admin = user_is_admin(context)

    if not is_admin:
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return None

    entry = context.user_data.get("code_edit_buffer")
    if not entry:
        return None

    _, status = await change_code(
        context.bot_data,
        query.from_user,
        entry["code"],
        entry.get("advice") or "",
        entry.get("parts") or "",
    )
    context.user_data.pop("code_edit_buffer", None)
    return escape_markdown(status), entry["code"]


async def handle_code_add(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, state: str
) -> None:
    user_data = context.user_data
    assert user_data is not None
    msg_id = user_data.get("last_msg_id")
    chat_id = update.effective_chat.id

    prompt = None

    if state == "turbine:code_add:code":
        existing_codes = context.bot_data.get("codes", {})

        if text in existing_codes:
            match = existing_codes[text]
            response = (
                f"⚠️ *Fault Code {escape_markdown(text)} already exists!*\n\n"
                f"*Advice:*\n{escape_markdown(match['advice'])}\n\n"
                f"*Parts:*\n{escape_markdown(match['parts'])}"
            )

            keyboard = [
                [
                    InlineKeyboardButton(
                        "📝 Edit",
                        callback_data=f"turbine:code_edit:{match['code']}",
                    ),
                    InlineKeyboardButton(
                        "🗑 Remove",
                        callback_data=f"turbine:code_confirm_del:{match['code']}",
                    ),
                ],
                [InlineKeyboardButton("🔙 Back", callback_data="turbine:home")],
            ]

            user_data["state"] = None
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=msg_id,
                text=response,
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
            return

        user_data["new_entry"] = {"code": text}
        user_data["state"] = "turbine:code_add:advice"
        prompt = f"✅ Code: `{text}`\n\nStep 2: Enter the *Advice/Solution*:"

    elif state == "turbine:code_add:advice":
        user_data["new_entry"]["advice"] = text
        user_data["state"] = "turbine:code_add:parts"
        prompt = "Step 3: Enter the *Suggested Parts* (or type 'None'):"

    elif state == "turbine:code_add:parts":
        user_data["new_entry"]["parts"] = text
        user_data["state"] = None
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text="⚠️ *Are you sure?*\n\n"
            f"Add `{escape_markdown(user_data['new_entry']['code'])}`",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "❌ No, Cancel", callback_data="turbine:admin_panel"
                        ),
                        InlineKeyboardButton(
                            "✅ Yes, Add", callback_data="turbine:code_add_yes"
                        ),
                    ]
                ]
            ),
        )
        return

    if msg_id and prompt:
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Back ", callback_data="turbine:home")]]
        )
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text=prompt,
            parse_mode="Markdown",
            reply_markup=kb,
        )


async def handle_code_edit(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    msg_id: int | None,
    updated: bool = False,
) -> None:
    entry = context.user_data.get("code_edit_buffer")
    if not entry:
        return

    status_line = (
        "Field updated! Select another or finish:"
        if updated
        else "Select a field to modify:"
    )

    text = (
        f"📝 *Editing Code:* `{entry['code']}`\n\n"
        f"*Advice:*\n{escape_markdown(entry['advice'] or '')}\n\n"
        f"*Parts:*\n{escape_markdown(entry['parts'] or '')}\n\n"
        f"{status_line}"
    )

    kb = [
        [
            InlineKeyboardButton(
                "💡 Change Advice",
                callback_data="turbine:code_edit_field:advice",
            )
        ],
        [
            InlineKeyboardButton(
                "🔧 Change Parts", callback_data="turbine:code_edit_field:parts"
            )
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="turbine:home"),
            InlineKeyboardButton(
                "✅ Finish & Save", callback_data="turbine:code_edit_save"
            ),
        ],
    ]

    await context.bot.edit_message_text(
        chat_id=chat_id,
        message_id=msg_id,
        text=text,
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode="Markdown",
    )


async def button_code_add_yes(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    assert context.user_data is not None
    entry = context.user_data.pop("new_entry", None)
    if entry is None:
        await handle_block(update, context)
        return
    _, status = await add_code(
        context.bot_data,
        update.effective_user,
        entry["code"],
        entry["advice"],
        entry["parts"],
    )
    await handle_block(update, context, status=escape_markdown(status))
