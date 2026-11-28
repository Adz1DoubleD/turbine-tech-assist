"""The admin panel: exports, notification settings and the admin tools."""

import io
from datetime import datetime

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.db import db_export, db_tables
from turbine_tech_assist.helpers import error_kb, is_owner
from turbine_tech_assist.settings import SETTINGS

from ...actions import local_now as local_now
from ...actions.transfers import EXPORTS, export_everything, export_name
from ...actions.users import NOTIFY_HELP, flip_notify, notify_switches
from ...helpers import user_is_admin


async def button_export(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not user_is_admin(context):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    table = query.data.split(":", 2)[2]
    chat_id = update.effective_chat.id
    if table == "all":
        if not is_owner(query.from_user.id):
            await query.answer("⚠️ Only the owner can do that.", show_alert=True)
            return
        await query.answer("📦 Packing everything…")
        data, counts = await export_everything()
        archive = io.BytesIO(data)
        await context.bot.send_document(
            chat_id=chat_id,
            document=archive,
            filename=f"turbine_tech_assist_content_{datetime.now():%Y%m%d_%H%M}.zip",
            caption="📦 *Everything exported*\n\n"
            + "\n".join(counts)
            + "\n\nPhotos and PDFs aren't included: they're the files in your files "
            "folder, listed in content.csv.",
            parse_mode="Markdown",
            reply_markup=error_kb(),
        )
        return

    rows = await db_tables(table)
    if not rows:
        text = f"Unknown table: {table}" if rows is None else f"{table} is empty."
        await context.bot.send_message(chat_id, text, reply_markup=error_kb())
        return

    await context.bot.send_document(
        chat_id=chat_id,
        document=db_export(rows),
        filename=f"{export_name(table)}_{datetime.now():%Y%m%d_%H%M}.csv",
        caption=(
            f"📤 *{EXPORTS[table]} exported*\n\n"
            f"{len(rows)} rows · {len(rows[0])} columns"
        ),
        parse_mode="Markdown",
        reply_markup=error_kb(),
    )


async def button_export_panel(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not user_is_admin(context):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    kb = [
        [InlineKeyboardButton(f"📤 {label}", callback_data=f"turbine:export:{table}")]
        for table, label in EXPORTS.items()
    ]
    if is_owner(query.from_user.id):
        kb.insert(
            0,
            [
                InlineKeyboardButton(
                    "📦 Everything (ZIP)", callback_data="turbine:export:all"
                )
            ],
        )
    kb.append([InlineKeyboardButton("🔙 Back", callback_data="turbine:admin_panel")])

    await query.edit_message_text(
        "📤 *Export*\n\nPick a table to download as CSV:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )


async def button_notify(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not is_owner(query.from_user.id):
        await query.answer("⚠️ Unauthorized: Admin access required.", show_alert=True)
        return

    await flip_notify(query.data.removeprefix("turbine:notify_users").lstrip(":"))
    kb = [
        [
            InlineKeyboardButton(
                f"{'✅' if on else '❌'} {label}",
                callback_data=f"turbine:notify_users:{verb}",
            )
        ]
        for verb, label, on in notify_switches()
    ]
    kb.append([InlineKeyboardButton("🔙 Back", callback_data="turbine:admin_panel")])

    await query.edit_message_text(
        f"🔔 *Notify Users*\n\n{NOTIFY_HELP}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )


async def handle_block(
    update: Update, context: ContextTypes.DEFAULT_TYPE, status: str | None = None
) -> None:
    query = update.callback_query
    is_admin = user_is_admin(context)
    if not is_admin:
        if query:
            await query.answer(
                "⚠️ Unauthorized: Admin access required.", show_alert=True
            )
        return

    text = status or "⚙️ *Admin Panel*\n\nSelect an option below:"

    user = update.effective_user
    owner = bool(user and is_owner(user.id))

    pending = sum(
        len(context.bot_data.get(f"pending_{kind}_requests", {}))
        for kind in ("access", "admin", "delete")
    )

    kb = [
        [InlineKeyboardButton("➕ Add Fault Code", callback_data="turbine:code_add")],
        [InlineKeyboardButton("➕ Add Spare Part", callback_data="turbine:part_add")],
        [
            InlineKeyboardButton(
                "📋 Edit Content", callback_data="turbine:content_manage:0"
            )
        ],
        [InlineKeyboardButton("👥 Users", callback_data="turbine:user_list")],
        [InlineKeyboardButton("📤 Export", callback_data="turbine:export_panel")],
    ]

    if owner:
        kb.insert(
            0,
            [
                InlineKeyboardButton(
                    f"📥 Requests ({pending})" if pending else "📥 Requests",
                    callback_data="turbine:pending",
                )
            ],
        )
        files = [
            a
            for a in (SETTINGS.content_items or {}).get("attachments", [])
            if a["status"] == "pending"
        ]
        if files:
            kb.append(
                [
                    InlineKeyboardButton(
                        f"📎 Pending Files ({len(files)})",
                        callback_data="turbine:content_files",
                    )
                ]
            )
        if context.bot_data.get("is_turbine_tech_assist"):
            kb.append(
                [InlineKeyboardButton("📥 Import", callback_data="turbine:import")]
            )
        kb.append(
            [InlineKeyboardButton("📢 Broadcast", callback_data="turbine:broadcast")]
        )
        kb.append(
            [
                InlineKeyboardButton(
                    "🔔 Notify Users", callback_data="turbine:notify_users"
                )
            ]
        )

    kb.append([InlineKeyboardButton("🔙 Back", callback_data="turbine:home")])

    if query:
        await query.edit_message_text(
            text=text,
            reply_markup=InlineKeyboardMarkup(kb),
            parse_mode="Markdown",
        )
    else:
        await context.bot.edit_message_text(
            chat_id=update.effective_chat.id,
            message_id=context.user_data.get("last_msg_id"),
            text=text,
            reply_markup=InlineKeyboardMarkup(kb),
            parse_mode="Markdown",
        )
