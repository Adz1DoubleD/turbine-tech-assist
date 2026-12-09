"""Pending changes: undoing edits and the owner's approval of delete requests."""

import html

from telegram import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.helpers import (
    PAGE_SIZE,
    is_owner,
    nav_row,
    page_count,
)

from ...actions.deletes import KINDS, decide_delete
from ...actions.undo import undo_change
from ...actions.users import pending_requests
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
    status = await undo_change(
        context.bot_data, query.from_user, query.data.split(":", 2)[2]
    )
    await query.answer(status, show_alert=True)
    if status.startswith("↩️"):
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
