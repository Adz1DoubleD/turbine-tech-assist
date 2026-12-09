"""Turbine turbine: start its bot, alone or beside a host, and the functions a host can use."""

import logging
import os
from typing import Any

import sentry_sdk
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from turbine_tech_assist.db import close_db, init_turbine_tech_assist_db
from turbine_tech_assist.helpers import (
    error_handler,
    error_handler_noise_filter,
    is_test_mode,
)

from .actions.users import register
from .blocks import handle_block
from .blocks.admin import broadcast as admin_broadcast
from .blocks.admin import files as admin_files
from .blocks.admin import imports as admin_imports
from .blocks.user import LOCKED_MARKUP, LOCKED_TEXT
from .buttons import handle_button
from .helpers import set_user_roles
from .settings import ENV_VARS, SETTINGS, setup
from .text_input import handle_text_input
from .weather import get_windquest_service, weather_block
from .web import add_web_routes

application = None

__all__ = [
    "add_web_routes",
    "get_windquest_service",
    "handle_button",
    "handle_text_input",
    "start_turbine_tech_assist_bot",
    "stop_turbine_tech_assist_bot",
    "turbine_tech_assist_block",
    "weather_block",
]


async def turbine_tech_assist_block(context: ContextTypes.DEFAULT_TYPE) -> dict:
    """The Turbine Tech Assist's main menu as a block: {"text": ..., "reply_markup": ...}.
    Once it has moved to the website, the block only points there."""
    if str(SETTINGS.moved).lower() in ("1", "true", "yes", "on"):
        address = (SETTINGS.website_url or "").rstrip("/")
        return {
            "text": f"🌐 *{SETTINGS.name} has moved to the website*\n\n"
            "Everything is there now: codes, parts, Task Lists and content. Create "
            "an account with your email to keep using it."
            + (f"\n\n{address}" if address else ""),
            "reply_markup": InlineKeyboardMarkup(
                [[InlineKeyboardButton("🌐 Open Website", url=address)]]
                if address
                else []
            ),
            "parse_mode": "Markdown",
        }
    return await handle_block(context)


async def start_turbine_tech_assist_bot(
    share_with: Application | None = None, env_prefix: str | None = None, **options: Any
) -> Application:
    """Start the Turbine Tech Assist's own bot and return its Application.

    share_with: a host's Application, so the host can show the Turbine Tech Assist's
    content and weather too.
    env_prefix: prefix for its environment variables, "TURBINE_TECH_ASSIST_" inside a
    host and none on its own.
    options: settings that override the environment, such as owner_id,
    alerts_chat_id, timezone, files_dir or test_mode.
    """
    global application
    if env_prefix is None:
        env_prefix = "" if share_with is None else "TURBINE_TECH_ASSIST_"
    setup(env_prefix, **options)
    missing = [
        f"{env_prefix}{ENV_VARS[name]}"
        for name in ("token", "owner_id", "db_url")
        if not vars(SETTINGS)[name]
    ]
    if missing:
        raise ValueError(
            f"Turbine Tech Assist needs these settings: {', '.join(missing)}"
        )
    if not SETTINGS.alerts_chat_id:
        SETTINGS.alerts_chat_id = SETTINGS.owner_id

    os.environ.setdefault("PTB_TIMEDELTA", "1")
    logging.getLogger("telegram").addFilter(error_handler_noise_filter)
    logging.getLogger("httpx").addFilter(error_handler_noise_filter)

    application = Application.builder().token(SETTINGS.token).build()
    application.bot_data["is_turbine_tech_assist"] = True

    await init_turbine_tech_assist_db(application)
    shared: dict[str, Any] = {
        "codes": {},
        "parts": [],
        "io_boards": {},
        "turbine_tech_assist_admins": {},
        "turbine_tech_assist_approved": set(),
        "pending_access_requests": {},
        "pending_admin_requests": {},
        "pending_delete_requests": {},
    }
    for key, default in shared.items():
        value = application.bot_data.setdefault(key, default)
        if share_with is not None:
            share_with.bot_data[key] = value

    moved = str(SETTINGS.moved).lower() in ("1", "true", "yes", "on")
    if moved:
        application.add_handler(CallbackQueryHandler(_moved_handler))
        application.add_handler(
            MessageHandler(~filters.UpdateType.CHANNEL_POSTS, _moved_handler)
        )
    else:
        application.add_handler(CommandHandler("start", _command_handler))
        application.add_handler(CallbackQueryHandler(_callback_handler))
        application.add_handler(
            MessageHandler(
                filters.TEXT & ~filters.COMMAND & ~filters.UpdateType.CHANNEL_POSTS,
                _text_handler,
            )
        )
        application.add_handler(
            MessageHandler(
                (filters.Document.ALL | filters.PHOTO)
                & ~filters.UpdateType.CHANNEL_POSTS,
                _file_handler,
            )
        )
    application.add_error_handler(error_handler)

    await application.initialize()
    await application.start()
    if not moved:
        try:
            await admin_broadcast.offer_update_note(application)
        except Exception as e:
            sentry_sdk.capture_exception(e)
    await application.updater.start_polling(allowed_updates=Update.ALL_TYPES)
    mode = "test mode" if is_test_mode() else "live"
    print(
        f"🚀 Turbine Tech Assist running on its own bot @{application.bot.username} ({mode})"
    )
    return application


async def stop_turbine_tech_assist_bot() -> None:
    """Stop the Turbine Tech Assist's bot and close its database connections."""
    global application
    if application is not None:
        if application.updater and application.updater.running:
            await application.updater.stop()
        if application.running:
            await application.stop()
        if application._initialized:
            await application.shutdown()
        application = None
    await close_db()


async def _moved_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    block = await turbine_tech_assist_block(context)
    if update.callback_query is not None:
        await update.callback_query.answer()
        try:
            await update.callback_query.edit_message_text(
                block["text"],
                reply_markup=block["reply_markup"],
                parse_mode="Markdown",
            )
        except BadRequest:
            pass
    elif update.effective_message is not None:
        await update.effective_message.reply_text(
            block["text"], reply_markup=block["reply_markup"], parse_mode="Markdown"
        )


async def _command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    try:
        await update.message.delete()
    except Exception:
        pass
    await register(update.effective_user)
    await set_user_roles(context, update.effective_user.id)
    if not context.user_data["is_approved"]:
        await update.message.reply_text(
            LOCKED_TEXT.format(name=SETTINGS.name),
            reply_markup=LOCKED_MARKUP,
            parse_mode="Markdown",
        )
        return
    block = await handle_block(context)
    await update.message.reply_text(
        block["text"],
        reply_markup=block["reply_markup"],
        parse_mode=block.get("parse_mode", "Markdown"),
    )


async def _callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query
    await set_user_roles(context, query.from_user.id)
    data = query.data

    if not context.user_data["is_approved"] and data not in (
        "cancel",
        "turbine:access_request",
    ):
        await query.answer()
        try:
            await query.edit_message_text(
                LOCKED_TEXT.format(name=SETTINGS.name),
                reply_markup=LOCKED_MARKUP,
                parse_mode="Markdown",
            )
        except BadRequest:
            pass
        return

    await handle_button(update, context)


async def _text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    if update.effective_user is None or context.user_data is None:
        return
    await set_user_roles(context, update.effective_user.id)
    if not context.user_data["is_approved"]:
        return
    await handle_text_input(update, context)


async def _file_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user is None or context.user_data is None:
        return
    await set_user_roles(context, update.effective_user.id)
    if (context.user_data.get("state") or "").startswith("turbine:import:"):
        await admin_imports.handle_file(update, context)
    elif context.user_data.get("is_admin"):
        await admin_files.handle_file(update, context)
