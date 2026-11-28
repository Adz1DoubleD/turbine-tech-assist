"""Photos and PDFs attached to content pages, and saving them to the files repo."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from turbine_tech_assist.helpers import escape_markdown, is_owner
from turbine_tech_assist.settings import SETTINGS

from ...actions.content import (
    file_problem,
    pending_files,
    remove_file,
    save_file,
    send_to_owner,
    set_file,
    where,
)
from .content import EXPIRED, TO_PANEL, handle_text


async def handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query
    user = query.from_user
    bits = query.data.split(":")
    action = bits[1]
    draft = context.user_data.get("content_draft") or {}
    node_id = int(bits[-1]) if bits[-1].isdigit() else draft.get("node")
    node = next(
        (n for n in SETTINGS.content_items["nodes"] if n["id"] == node_id), None
    )
    text, kb = EXPIRED, [[TO_PANEL]]

    if action == "content_edit" and bits[2] == "file" and node:
        attached = any(
            a["node_id"] == node["id"] for a in SETTINGS.content_items["attachments"]
        )
        if attached and not is_owner(user.id):
            await query.answer(
                "⚠️ Only the owner can replace or remove a file.", show_alert=True
            )
            return
        context.user_data["content_draft"] = {"node": node["id"], "field": "file"}
        context.user_data["state"] = "turbine:content_edit:file"
        text = (
            f"📎 *File* · {escape_markdown(where(node['id']))}\n\n"
            "Send the PDF or photo"
            + (" to replace the one there now." if attached else ".")
        )
        kb = (
            [
                [
                    InlineKeyboardButton(
                        "🗑 Remove File",
                        callback_data=f"turbine:content_file_rm:{node['id']}",
                    )
                ]
            ]
            if attached
            else []
        ) + [
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data=f"turbine:content_manage:{node['id']}",
                )
            ]
        ]

    elif (
        query.data == "turbine:content_edit:save"
        and node
        and draft.get("field") == "file"
        and draft.get("file")
    ):
        status = await set_file(user, node, draft["file"])
        context.user_data.pop("content_draft", None)
        text = escape_markdown(status)
        kb = [
            [
                InlineKeyboardButton(
                    "👀 Open It", callback_data=f"turbine:content:{node['id']}"
                ),
                InlineKeyboardButton(
                    "📋 Edit Content",
                    callback_data=f"turbine:content_manage:{node['id']}",
                ),
            ],
            [TO_PANEL],
        ]

    elif action == "content_file_rm" and node and is_owner(user.id):
        if len(bits) == 3:
            text = (
                f"⚠️ *Remove the file?*\n\n{escape_markdown(where(node['id']))} "
                "keeps its text."
            )
            kb = [
                [
                    InlineKeyboardButton(
                        "❌ No, Cancel",
                        callback_data=f"turbine:content_manage:{node['id']}",
                    ),
                    InlineKeyboardButton(
                        "✅ Yes, Remove",
                        callback_data=f"turbine:content_file_rm:yes:{node['id']}",
                    ),
                ]
            ]
        else:
            context.user_data["state"] = None
            text = escape_markdown(await remove_file(user, node))
            kb = [
                [
                    InlineKeyboardButton(
                        "👀 Open It", callback_data=f"turbine:content:{node['id']}"
                    ),
                    InlineKeyboardButton(
                        "📋 Edit Content",
                        callback_data=f"turbine:content_manage:{node['id']}",
                    ),
                ],
                [TO_PANEL],
            ]

    elif action == "content_files" and is_owner(user.id):
        pending = pending_files()
        repo = SETTINGS.files_repo and SETTINGS.files_repo_token
        done = ""
        chosen = next(
            (
                a
                for a in pending
                if len(bits) == 4
                and a["id"] == int(bits[3])
                and a["status"] == "pending"
            ),
            None,
        )
        if len(bits) == 4 and bits[2] == "send":
            if chosen:
                await send_to_owner(chosen)
            await query.answer("📤 Sent." if chosen else "Already saved.")
            return
        if len(bits) == 4 and bits[2] == "save":
            if not chosen or not (repo or SETTINGS.files_dir):
                await query.answer("Already saved.")
                return
            await query.answer("💾 Saving to the repo…" if repo else "💾 Saving…")
            reply = await save_file(chosen)
            if query.message.caption is not None:
                try:
                    await query.edit_message_caption(
                        caption=reply,
                        reply_markup=InlineKeyboardMarkup(
                            [[InlineKeyboardButton("❌ Close", callback_data="cancel")]]
                        ),
                    )
                except BadRequest:
                    pass
                return
            done = f"{escape_markdown(reply)}\n\n"
            pending = pending_files()
        text = done + (
            f"📎 *Pending Files* ({len(pending)})\n\n"
            "These were added in the bot but aren't in the files folder yet. "
            + (
                "Tap 💾 to save one to the repo, or save it yourself as shown. "
                "The bot marks it saved when it next starts."
                if repo
                else "Tap 💾 to save one in the files folder, or save it yourself "
                "as shown."
            )
            + "\n\n"
            + (
                "\n".join(
                    f"• {escape_markdown(where(a['node_id']))}: `{a['path']}`"
                    + (
                        " (in the repo, live after the next deploy)"
                        if a["status"] == "committed"
                        else ""
                    )
                    for a in pending
                )
                or "Nothing waiting."
            )
        )
        kb = [
            [
                InlineKeyboardButton(
                    f"📤 {where(a['node_id'])[:30]}",
                    callback_data=f"turbine:content_files:send:{a['id']}",
                )
            ]
            + (
                [
                    InlineKeyboardButton(
                        "💾 Save",
                        callback_data=f"turbine:content_files:save:{a['id']}",
                    )
                ]
                if repo or SETTINGS.files_dir
                else []
            )
            for a in pending[:20]
            if a["status"] == "pending"
        ] + [[TO_PANEL]]

    markup = InlineKeyboardMarkup(kb)
    if query.message.text:
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=markup)
        context.user_data["last_msg_id"] = query.message.message_id
    else:
        sent = await context.bot.send_message(
            query.message.chat_id, text, parse_mode="Markdown", reply_markup=markup
        )
        context.user_data["last_msg_id"] = sent.message_id


async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    state = context.user_data.get("state")
    draft = context.user_data.get("content_draft") or {}
    if SETTINGS.content_items is None or state not in (
        "turbine:content_add:body",
        "turbine:content_edit:file",
    ):
        return
    try:
        await message.delete()
    except Exception:
        pass

    node = next(
        (n for n in SETTINGS.content_items["nodes"] if n["id"] == draft.get("node")),
        None,
    )
    if message.photo:
        file, kind = message.photo[-1], "photo"
    elif message.document and message.document.mime_type == "application/pdf":
        file, kind = message.document, "document"
    else:
        file, kind = message.document or message.photo, None
    problem = file_problem(
        kind,
        getattr(file, "file_size", 0) or 0,
        getattr(file, "file_unique_id", None),
    )
    if problem:
        await context.bot.edit_message_text(
            chat_id=update.effective_chat.id,
            message_id=context.user_data.get("last_msg_id"),
            text=f"⚠️ {problem}\n\nSend a PDF or photo:",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "❌ Cancel",
                            callback_data="turbine:content_manage:"
                            f"{node['id'] if node else draft.get('parent') or 0}",
                        )
                    ]
                ]
            ),
        )
        return

    draft["file"] = {
        "type": kind,
        "file_id": file.file_id,
        "file_unique_id": file.file_unique_id,
    }
    await handle_text(
        update, context, (node["body"] or "") if node else (message.caption or "")
    )
