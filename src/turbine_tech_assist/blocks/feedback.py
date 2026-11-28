"""Sending feedback to the owner."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from ..actions.users import send_feedback


async def button_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query
    await query.answer()
    context.user_data["state"] = "turbine:feedback"
    context.user_data["last_msg_id"] = query.message.message_id
    await query.edit_message_text(
        "💬 *Feedback*\n\nWhat would you like to tell the admins? "
        "Send it as a message, up to 1,000 characters.\n\n"
        "_For example: advice that's out of date, or a manual that's missing._",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Cancel", callback_data="turbine:home")]]
        ),
    )


async def handle_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> None:
    assert context.user_data is not None
    context.user_data["state"] = None
    status = await send_feedback(update.effective_user, text)

    reply_markup = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 Back", callback_data="turbine:home")]]
    )
    msg_id = context.user_data.get("last_msg_id")
    if msg_id:
        try:
            await context.bot.edit_message_text(
                chat_id=update.effective_chat.id,
                message_id=msg_id,
                text=status,
                reply_markup=reply_markup,
            )
            return
        except Exception:
            pass
    await context.bot.send_message(
        chat_id=update.effective_chat.id, text=status, reply_markup=reply_markup
    )
