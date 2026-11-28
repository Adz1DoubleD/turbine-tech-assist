"""Pending changes: undoing edits and the owner's approval of delete requests."""

import html
from typing import Any

from telegram import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.db import (
    attachments_remove,
    content_update,
    fault_code_add,
    part_update,
)
from turbine_tech_assist.helpers import (
    PAGE_SIZE,
    is_owner,
    nav_row,
    page_count,
)
from turbine_tech_assist.settings import SETTINGS

from ...actions import local_now
from ...actions.deletes import KINDS, decide_delete
from ...actions.users import pending_requests
from ...notify import send_notification_turbine_tech_assist
from .users import OWNER_ONLY, edit


async def button_delete_requests(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not is_owner(query.from_user.id):
        await query.answer("⚠️ Only the owner can do that.", show_alert=True)
        return

    status = ""
    bits = query.data.split(":")
    if len(bits) >= 4:
        status = await decide_delete(context.bot_data, int(bits[3]), bits[2] == "yes")

    if len(bits) == 3 or query.data.endswith(":p"):
        await show_pending(query, context, status=html.escape(status) or None)
        return
    await query.edit_message_text(
        status,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Close", callback_data="cancel")]]
        ),
    )


async def button_undo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not is_owner(query.from_user.id):
        await query.answer("⚠️ Only the owner can do that.", show_alert=True)
        return

    _, _, kind, item_id, index = query.data.split(":")
    if kind == "file":
        attachments = (SETTINGS.content_items or {}).get("attachments", [])
        added = next((a for a in attachments if str(a.get("id")) == item_id), None)
        if not added or any(
            a["node_id"] == added["node_id"] and a is not added for a in attachments
        ):
            await query.answer(
                "⚠️ That file has been removed or replaced since, so this can't "
                "be undone.",
                show_alert=True,
            )
            return
        await attachments_remove(added["node_id"])
        attachments[:] = [a for a in attachments if a is not added]
        page: Any = next(
            (n for n in SETTINGS.content_items["nodes"] if n["id"] == added["node_id"]),
            {},
        )
        await send_notification_turbine_tech_assist(
            query.from_user,
            "content_edited",
            page.get("title", ""),
            message="File removed (undone)",
        )
        await query.answer("↩️ Undone. The file is off the page.", show_alert=True)
        await query.edit_message_reply_markup(
            InlineKeyboardMarkup(
                [[InlineKeyboardButton("❌ Close", callback_data="cancel")]]
            )
        )
        return
    item: Any
    if kind == "content":
        item = next(
            (
                n
                for n in (SETTINGS.content_items or {}).get("nodes", [])
                if str(n["id"]) == item_id
            ),
            None,
        )
    elif kind == "code":
        item = next(
            (
                c
                for c in context.bot_data.get("codes", {}).values()
                if str(c.get("id")) == item_id
            ),
            None,
        )
    else:
        item = next(
            (
                p
                for p in context.bot_data.get("parts", [])
                if str(p.get("id")) == item_id
            ),
            None,
        )
    edits = (item or {}).get("edits") or []
    changes = edits[int(index)].get("changes") if int(index) < len(edits) else None

    if not changes:
        await query.answer("⚠️ That edit can't be undone any more.", show_alert=True)
        return
    if any((item.get(f) or "") != (new or "") for f, (_, new) in changes.items()):
        await query.answer(
            "⚠️ It's been changed again since, so this edit can't be undone.",
            show_alert=True,
        )
        return

    user = query.from_user
    editor = f"@{user.username}" if user.username else user.full_name
    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    back = {f: [new, old] for f, (old, new) in changes.items()}

    if kind == "content":
        for field, (old, new) in changes.items():
            await content_update(
                item["id"], field, old, user.id, editor, edited_at, new
            )
            item[field] = old
        await send_notification_turbine_tech_assist(
            user, "content_edited", item["title"], message="Undone"
        )
    elif kind == "code":
        restored = {**item, **{f: old for f, (old, _) in changes.items()}}
        await fault_code_add(
            code=item["code"],
            advice=restored.get("advice"),
            parts=restored.get("parts"),
            edited_by=editor,
            edited_at=edited_at,
            changes=back,
        )
        item.update(advice=restored.get("advice"), parts=restored.get("parts"))
        await send_notification_turbine_tech_assist(
            user, "code_edited", item["code"], item.get("advice"), item.get("parts")
        )
    else:
        restored = {f: old for f, (old, _) in changes.items()}
        await part_update(
            int(item_id),
            restored,
            editor,
            edited_at,
            old={f: new for f, (_, new) in changes.items()},
        )
        item.update(restored)
        await send_notification_turbine_tech_assist(
            user,
            "part_edited",
            item["part_no"],
            item["description"],
            message="; ".join(
                f"{f}: {new or 'None'} → {old or 'None'}"
                for f, (old, new) in changes.items()
            ),
        )

    item["edits"] = edits + [{"by": editor, "at": edited_at, "changes": back}]
    await query.answer("↩️ Undone.", show_alert=True)
    await query.edit_message_reply_markup(
        InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Close", callback_data="cancel")]]
        )
    )


async def show_pending(
    query: CallbackQuery | None,
    context: ContextTypes.DEFAULT_TYPE,
    status: str | None = None,
    page: int | None = None,
) -> None:
    assert context.user_data is not None
    requests = pending_requests(context.bot_data) + [
        (r["id"], r, "delete")
        for r in context.bot_data.get("pending_delete_requests", {}).values()
    ]
    pages = page_count(len(requests))
    if page is None:
        page = context.user_data.get("pending_page", 0)
    page = min(max(page, 0), pages - 1)
    context.user_data["pending_page"] = page
    shown = requests[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    text = f"{status}\n\n" if status else ""
    text += f"📥 <b>Requests</b> ({len(requests)})\n\n"
    if not requests:
        text += "Nothing waiting."
    else:
        text += "\n".join(
            f"• {html.escape(str(r['name'] or r['user_id']))} wants to delete the "
            f"{KINDS[r['kind']]}: {html.escape(r['label'])}"
            if kind == "delete"
            else f"• {html.escape(str(r))} wants "
            f"{'admin' if kind == 'admin' else 'access'}"
            for _, r, kind in shown
        )
        if pages > 1:
            text += f"\n\nPage {page + 1} of {pages}"

    kb = [
        [
            InlineKeyboardButton(
                f"✅ Delete {r['label'][:30]}",
                callback_data=f"turbine:delreq:yes:{uid}:p",
            ),
            InlineKeyboardButton("❌ Keep", callback_data=f"turbine:delreq:no:{uid}:p"),
        ]
        if kind == "delete"
        else [
            InlineKeyboardButton(
                f"✅ {r}{' (admin)' if kind == 'admin' else ''}",
                callback_data=f"turbine:{kind}:approve:{uid}:p",
            ),
            InlineKeyboardButton(
                "❌ Deny", callback_data=f"turbine:{kind}:deny:{uid}:p"
            ),
        ]
        for uid, r, kind in shown
    ]
    kb += nav_row("turbine:pending:", page, pages)
    kb.append(
        [InlineKeyboardButton("🔙 Admin Panel", callback_data="turbine:admin_panel")]
    )
    await edit(query, text, kb)


async def button_pending(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not is_owner(query.from_user.id):
        await query.answer(OWNER_ONLY, show_alert=True)
        return
    parts = query.data.split(":")
    page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    await show_pending(query, context, page=page)
