"""Editing the content: adding, renaming, rewriting and deleting folders and pages."""

from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from turbine_tech_assist.helpers import escape_markdown, is_owner
from turbine_tech_assist.settings import SETTINGS

from ...actions.content import (
    MAX_TITLE,
    add_item,
    body_limit,
    change_item,
    remove_item,
    title_problem,
    where,
)

TO_PANEL = InlineKeyboardButton("🔙 Admin Panel", callback_data="turbine:admin_panel")
EXPIRED = "⚠️ That has expired. Start again from the Admin Panel."


async def handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    query = update.callback_query
    if SETTINGS.content_items is None:
        await query.answer(
            "⚠️ The content couldn't be loaded, so it can't be changed. Check the logs.",
            show_alert=True,
        )
        return

    nodes = SETTINGS.content_items["nodes"]
    user = query.from_user
    bits = query.data.split(":")
    action = bits[1]
    draft = context.user_data.get("content_draft") or {}
    node_id = int(bits[-1]) if bits[-1].isdigit() else draft.get("node")
    node = next((n for n in nodes if n["id"] == node_id), None)
    text, kb = EXPIRED, [[TO_PANEL]]

    if (
        action in ("content_files", "content_file_rm")
        or bits[2:3] == ["file"]
        or (query.data == "turbine:content_edit:save" and draft.get("field") == "file")
    ):
        from .files import handle_button as handle_file_button

        await handle_file_button(update, context)
        return

    if action == "content_manage":
        context.user_data["state"] = None
        context.user_data.pop("content_draft", None)
        here = node["id"] if node else 0
        up = (
            InlineKeyboardButton(
                "🔙 Back",
                callback_data=f"turbine:content_manage:{node['parent_id'] or 0}",
            )
            if node
            else TO_PANEL
        )
        if node and node["type"] == "page":
            files = sum(
                a["node_id"] == node["id"]
                for a in SETTINGS.content_items["attachments"]
            )
            body = node["body"] or ""
            text = (
                f"📋 *Edit Content* · {escape_markdown(where(here))}\n\n📄 Page"
                + (f" · 📎 {files} file{'s' if files > 1 else ''}" if files else "")
                + (
                    f"\n\n{escape_markdown(body[:300])}"
                    + ("…" if len(body) > 300 else "")
                    if body
                    else ""
                )
            )
            kb = [
                [
                    InlineKeyboardButton(
                        "✏️ Edit", callback_data=f"turbine:content_edit:{here}"
                    ),
                    InlineKeyboardButton(
                        "🗑 Delete", callback_data=f"turbine:content_del:{here}"
                    ),
                ],
                [up],
            ]
        else:
            items = [
                InlineKeyboardButton(
                    f"{'📁' if n['type'] == 'folder' else '📄'} {n['title']}",
                    callback_data=f"turbine:content_manage:{n['id']}",
                )
                for n in sorted(
                    nodes,
                    key=lambda n: (
                        (n["title"].lower(),)
                        if not here
                        else (n["sort_order"], n["id"])
                    ),
                )
                if (n["parent_id"] or 0) == here
            ]
            text = (
                f"📋 *Edit Content* · {escape_markdown(where(node and here))}\n\n"
                + (
                    "Tap an item to change it, or add a new one here."
                    if items
                    else "Nothing here yet."
                )
            )
            kb = [items[i : i + 2] for i in range(0, len(items), 2)]
            kb.append(
                [
                    InlineKeyboardButton(
                        "➕ Add Here",
                        callback_data=f"turbine:content_add:in:{here}",
                    )
                ]
                + (
                    [
                        InlineKeyboardButton(
                            "✏️ Rename",
                            callback_data=f"turbine:content_edit:{here}",
                        ),
                        InlineKeyboardButton(
                            "🗑 Delete",
                            callback_data=f"turbine:content_del:{here}",
                        ),
                    ]
                    if node
                    else []
                )
            )
            kb.append([up])

    elif action == "content_add" and bits[2] == "in":
        parent = node["id"] if node else None
        context.user_data["content_draft"] = {"parent": parent}
        text = (
            f"📝 *Add Content* · {escape_markdown(where(parent))}\n\n"
            "Add a page (text people read) or a folder (a list of more pages)?"
        )
        kb = [
            [
                InlineKeyboardButton(
                    "📄 Page", callback_data="turbine:content_add:type:page"
                ),
                InlineKeyboardButton(
                    "📁 Folder", callback_data="turbine:content_add:type:folder"
                ),
            ],
            [
                InlineKeyboardButton(
                    "🔙 Back", callback_data=f"turbine:content_manage:{parent or 0}"
                )
            ],
        ]

    elif action == "content_add" and bits[2] == "type" and "parent" in draft:
        draft["type"] = bits[3]
        context.user_data["state"] = "turbine:content_add:title"
        text = (
            f"📝 *New {'page' if bits[3] == 'page' else 'folder'}* · "
            f"{escape_markdown(where(draft['parent']))}\n\n"
            f"Type its title (up to {MAX_TITLE} characters):"
        )

    elif query.data == "turbine:content_add:save" and draft.get("title"):
        node, status = await add_item(
            user,
            draft["parent"],
            draft["type"],
            draft["title"],
            draft.get("body"),
            draft.get("file"),
        )
        context.user_data.pop("content_draft", None)
        text = escape_markdown(status)
        kb = (
            [[TO_PANEL]]
            if node is None
            else [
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
        )

    elif action == "content_edit" and bits[2].isdigit() and node:
        text = (
            f"✏️ *Edit* · {escape_markdown(where(node['id']))}\n\n"
            "What do you want to change?"
        )
        kb = [
            [
                InlineKeyboardButton(
                    "🏷 Title",
                    callback_data=f"turbine:content_edit:title:{node['id']}",
                )
            ]
            + (
                [
                    InlineKeyboardButton(
                        "📝 Text",
                        callback_data=f"turbine:content_edit:body:{node['id']}",
                    )
                ]
                if node["type"] == "page"
                else []
            )
            + (
                [
                    InlineKeyboardButton(
                        "📎 File",
                        callback_data=f"turbine:content_edit:file:{node['id']}",
                    )
                ]
                if node["type"] == "page"
                and context.bot_data.get("is_turbine_tech_assist")
                and SETTINGS.files_dir
                else []
            ),
            [
                InlineKeyboardButton(
                    "🔙 Back",
                    callback_data=f"turbine:content_manage:{node['id']}",
                )
            ],
        ]

    elif action == "content_edit" and bits[2] in ("title", "body") and node:
        field = bits[2]
        context.user_data["content_draft"] = {"node": node["id"], "field": field}
        context.user_data["state"] = f"turbine:content_edit:{field}"
        name = "title" if field == "title" else "text"
        text = (
            f"✏️ *{name.capitalize()}* · {escape_markdown(where(node['id']))}\n\n"
            f"Now:\n{escape_markdown(node[field] or '')}\n\n"
            f"Type the new {name}. It replaces what's there now, so copy anything "
            "you want to keep."
        )
        kb = [
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data=f"turbine:content_manage:{node['id']}",
                )
            ]
        ]

    elif query.data == "turbine:content_edit:save" and node and "value" in draft:
        _, status = await change_item(user, node, draft["field"], draft["value"])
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

    elif action == "content_del" and node:
        back = InlineKeyboardButton(
            "❌ No, Cancel",
            callback_data=f"turbine:content_manage:{node['id']}",
        )
        owner = is_owner(user.id)
        if any(n["parent_id"] == node["id"] for n in nodes):
            await query.answer(
                "⚠️ That folder has pages in it. Delete them first.",
                show_alert=True,
            )
            return
        if len(bits) == 3:
            text = (
                f"⚠️ *Are you sure?*\n\nDelete {escape_markdown(where(node['id']))}"
                + (
                    ""
                    if owner
                    else "\n\nThe owner has to approve it before it's removed."
                )
            )
            kb = [
                [
                    back,
                    InlineKeyboardButton(
                        "✅ Yes, Delete" if owner else "✅ Yes, Ask the Owner",
                        callback_data=f"turbine:content_del:yes:{node['id']}",
                    ),
                ]
            ]
        else:
            text = escape_markdown(
                await remove_item(context.bot_data, update.effective_user, node)
            )
            kb = [
                [
                    InlineKeyboardButton(
                        "🔙 Back",
                        callback_data="turbine:content_manage:"
                        + str(node["id"] if not owner else node["parent_id"] or 0),
                    )
                ]
            ]

    markup = InlineKeyboardMarkup(kb)
    if query.message.text:
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=markup)
        context.user_data["last_msg_id"] = query.message.message_id
    else:
        sent = await context.bot.send_message(
            query.message.chat_id, text, parse_mode="Markdown", reply_markup=markup
        )
        context.user_data["last_msg_id"] = sent.message_id


async def handle_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> None:
    assert context.user_data is not None
    state = context.user_data.get("state")
    draft = context.user_data.get("content_draft") or {}
    nodes = SETTINGS.content_items["nodes"] if SETTINGS.content_items else []
    node: Any = next((n for n in nodes if n["id"] == draft.get("node")), None)
    chat_id = update.effective_chat.id
    msg_id = context.user_data.get("last_msg_id")
    cancel = InlineKeyboardButton(
        "❌ Cancel",
        callback_data="turbine:content_manage:"
        f"{node['id'] if node else draft.get('parent') or 0}",
    )
    if state and state.endswith(":body") and update.message.entities:
        raw = update.message.text.encode("utf-16-le")
        marks = {"bold": "*", "italic": "_", "code": "`"}
        parts, pos = [], 0
        for e in sorted(update.message.entities, key=lambda e: e.offset):
            if e.offset < pos or (e.type not in marks and e.type != "text_link"):
                continue
            inner = raw[e.offset * 2 : (e.offset + e.length) * 2].decode("utf-16-le")
            parts.append(raw[pos * 2 : e.offset * 2].decode("utf-16-le"))
            parts.append(
                f"[{inner}]({e.url})"
                if e.type == "text_link"
                else f"{marks[e.type]}{inner}{marks[e.type]}"
            )
            pos = e.offset + e.length
        parts.append(raw[pos * 2 :].decode("utf-16-le"))
        text = "".join(parts).strip()
    if "parent" not in draft and not node:
        context.user_data["state"] = None
        return

    parent = draft["parent"] if "parent" in draft else node["parent_id"]
    title = text if state.endswith(":title") else (node or draft)["title"]
    attached = draft.get("file") or (
        node
        and any(
            a["node_id"] == node["id"] for a in SETTINGS.content_items["attachments"]
        )
    )
    limit = body_limit(title, bool(attached))

    problem = None
    if state.endswith(":title"):
        problem = title_problem(parent, text, draft.get("node"))
    elif len(text) > limit:
        problem = f"Keep the text to {limit} characters. It's {len(text)}."

    if problem:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text=f"⚠️ {problem}\n\nType it again:",
            reply_markup=InlineKeyboardMarkup([[cancel]]),
        )
        return

    if state == "turbine:content_add:title" and draft.get("type") == "page":
        draft["title"] = text
        context.user_data["state"] = "turbine:content_add:body"
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text=f"📝 *{title}*\n\nNow type the text for the page"
            + (
                ", or send a PDF or photo. Text sent with it becomes its caption."
                if context.bot_data.get("is_turbine_tech_assist") and SETTINGS.files_dir
                else ":"
            ),
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[cancel]]),
        )
        return

    if state == "turbine:content_add:title":
        draft["title"] = text
    elif state == "turbine:content_add:body":
        draft["body"] = text
    else:
        draft["value"] = text

    if node:
        body = text if draft["field"] == "body" else node["body"]
        save = "turbine:content_edit:save"
        is_page = node["type"] == "page"
    else:
        body = draft.get("body")
        save = "turbine:content_add:save"
        is_page = draft["type"] == "page"

    context.user_data["state"] = None
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("✅ Save", callback_data=save), cancel]]
    )
    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text=f"👀 *Preview*\n\n*{title}*\n\n"
            + (body or "" if is_page else "📁 Folder")
            + {"photo": "\n\n📎 Photo attached", "document": "\n\n📎 PDF attached"}.get(
                (draft.get("file") or {}).get("type") or "", ""
            ),
            parse_mode="Markdown",
            reply_markup=kb,
        )
    except BadRequest as e:
        if "parse" not in str(e).lower():
            raise
        context.user_data["state"] = state
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text="⚠️ Telegram can't show that formatting. There's probably an "
            "unclosed * or _ in it. Fix it and send it again:",
            reply_markup=InlineKeyboardMarkup([[cancel]]),
        )
