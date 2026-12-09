"""Importing the turbine list and IO board pin-outs from a CSV file."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.helpers import escape_markdown, is_owner

from ...actions.transfers import (
    IMPORTS,
    MAX_IMPORT_BYTES,
    import_summary,
    read_import,
    save_import,
)

TO_IMPORT = InlineKeyboardButton("🔙 Import", callback_data="turbine:import")


async def handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query
    if not is_owner(query.from_user.id) or not context.bot_data.get(
        "is_turbine_tech_assist"
    ):
        await query.answer(
            "⚠️ Only the owner can import, in the Turbine Tech Assist bot.",
            show_alert=True,
        )
        return

    bits = query.data.split(":")
    context.user_data["last_msg_id"] = query.message.message_id

    if len(bits) == 2:
        context.user_data["state"] = None
        text = (
            "📥 *Import*\n\nReplace every turbine, IO board pin or task list from a CSV "
            "file. To start from what's there now, use 📤 Export, edit the file, "
            "and send it back here."
        )
        kb = [
            [
                InlineKeyboardButton(label, callback_data=f"turbine:import:{k}")
                for k, (label, *_) in IMPORTS.items()
            ],
            [
                InlineKeyboardButton(
                    "🔙 Admin Panel", callback_data="turbine:admin_panel"
                )
            ],
        ]

    elif bits[2] in IMPORTS:
        label, required, optional, thing = IMPORTS[bits[2]]
        context.user_data["state"] = f"turbine:import:{bits[2]}"
        text = (
            f"📥 *{label}*\n\nSend a CSV file with these columns:\n"
            f"`{', '.join(required + optional)}`\n\n"
            f"It replaces every {thing}. You'll see what changes before anything "
            "is saved."
        )
        kb = [[TO_IMPORT]]

    elif bits[2] == "save" and context.user_data.get("import_draft"):
        draft = context.user_data.pop("import_draft")
        text = await save_import(context.bot_data, draft["kind"], draft["rows"])
        kb = [[TO_IMPORT]]

    else:
        context.user_data.pop("import_draft", None)
        text, kb = "Nothing was imported.", [[TO_IMPORT]]

    await query.edit_message_text(
        text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(kb)
    )


async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    kind = (context.user_data.get("state") or "").split(":")[-1]
    message = update.message
    if kind not in IMPORTS or not is_owner(update.effective_user.id):
        return
    try:
        await message.delete()
    except Exception:
        pass

    document = message.document
    rows: list[dict] = []
    if not document:
        errors = ["Send the list as a .csv file."]
    elif (document.file_size or 0) > MAX_IMPORT_BYTES:
        errors = ["That file is over 1 MB."]
    elif not (document.file_name or "").lower().endswith(".csv"):
        errors = ["Send the list as a .csv file."]
    else:
        data = await (await document.get_file()).download_as_bytearray()
        rows, errors = read_import(kind, document.file_name or "", bytes(data))

    kb = [[TO_IMPORT]]
    if errors:
        summary = (
            "⚠️ *Nothing was saved.* Fix these and send the file again:\n\n"
            + "\n".join(f"• {escape_markdown(e)}" for e in errors[:10])
            + (f"\n…and {len(errors) - 10} more." if len(errors) > 10 else "")
        )
    else:
        context.user_data["state"] = None
        context.user_data["import_draft"] = {"kind": kind, "rows": rows}
        headline, counts = import_summary(context.bot_data, kind, rows)
        summary = f"📥 *{escape_markdown(headline)}*\n\n{escape_markdown(counts)}"
        kb = [
            [
                InlineKeyboardButton("✅ Import", callback_data="turbine:import:save"),
                InlineKeyboardButton(
                    "❌ Cancel", callback_data="turbine:import:cancel"
                ),
            ]
        ]

    await context.bot.edit_message_text(
        chat_id=update.effective_chat.id,
        message_id=context.user_data.get("last_msg_id"),
        text=summary,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )
