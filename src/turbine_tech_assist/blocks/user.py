"""The user panel: notifications and asking for access or admin rights."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.db import user_notifications_get, user_notifications_toggle

from ..actions.users import request_role
from ..notify import alert_markup
from . import handle_block


async def button_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query
    user_id = query.from_user.id
    context.user_data["state"] = None
    admin = context.user_data.get(
        "is_admin", not context.bot_data.get("is_turbine_tech_assist")
    )

    if query.data == "turbine:notifications:toggle":
        enabled = await user_notifications_toggle(user_id)
    else:
        enabled = await user_notifications_get(user_id)

    status = "🔔 *On*" if enabled else "🔕 *Off*"

    kb = [
        [
            InlineKeyboardButton(
                "🔕 Turn Off Notifications" if enabled else "🔔 Turn On Notifications",
                callback_data="turbine:notifications:toggle",
            )
        ],
    ]
    if not admin:
        kb.append(
            [
                InlineKeyboardButton(
                    "🙋 Request Admin", callback_data="turbine:admin:request"
                )
            ]
        )
    kb.append([InlineKeyboardButton("🔙 Back", callback_data="turbine:home")])

    await query.edit_message_text(
        f"👤 *Settings*\n\n"
        f"*Code Update Notifications:* {status}\n"
        f"_Announcements from the admin always come through._",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )


async def button_alert_toggle(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    enabled = await user_notifications_toggle(query.from_user.id)
    await query.edit_message_reply_markup(reply_markup=alert_markup(bool(enabled)))
    await query.answer("🔔 Notifications on" if enabled else "🔕 Notifications off")


LOCKED_TEXT = (
    "🔒 *{name} Bot*\n\nAccess is by approval. Tap below to ask the admin for access."
)
LOCKED_MARKUP = InlineKeyboardMarkup(
    [
        [
            InlineKeyboardButton(
                "🙋 Request Access", callback_data="turbine:access_request"
            )
        ]
    ]
)


async def button_request_access(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    status = await request_role(context.bot_data, query.from_user, "access")
    await query.answer(status, show_alert=True)


async def button_request_admin(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if context.user_data.get("is_admin"):
        await query.answer("You already have admin access.", show_alert=True)
        block = await handle_block(context)
        await query.edit_message_text(
            block["text"],
            reply_markup=block["reply_markup"],
            parse_mode=block.get("parse_mode", "Markdown"),
        )
        return
    status = await request_role(context.bot_data, query.from_user, "admin")
    await query.answer(status, show_alert=True)
