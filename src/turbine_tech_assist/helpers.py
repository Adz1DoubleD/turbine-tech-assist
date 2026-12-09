"""Shared helpers: owner checks, error handling, searches and the content."""

import difflib
import re
import traceback
from pathlib import Path
from typing import Any

import sentry_sdk
from telegram import (
    Bot,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import turbine_tech_assist
from turbine_tech_assist.settings import SETTINGS, SKIPPED_WORDS

PAGE_SIZE = 10
ERROR_REPLY = "⚠️ Something went wrong. It's been logged."


def is_test_mode() -> bool:
    return str(SETTINGS.test_mode).lower() in ("1", "true", "yes", "on")


def is_owner(user_id: Any) -> bool:
    chat_id = SETTINGS.owner_id
    if not chat_id:
        return False
    try:
        return int(user_id) == int(chat_id)
    except (TypeError, ValueError):
        return False


def own_bot(context: ContextTypes.DEFAULT_TYPE) -> Bot:
    if (
        context.bot_data.get("is_turbine_tech_assist")
        or turbine_tech_assist.application is None
    ):
        return context.bot
    return turbine_tech_assist.application.bot


def escape_markdown(text: object) -> str:
    escape_chars = r"_*[`"
    return re.sub(f"([{re.escape(escape_chars)}])", r"\\\1", str(text))


def error_kb(block: str | None = None) -> InlineKeyboardMarkup:
    text = f"🔙 Back to {block.capitalize()}" if block else "❌ Close"
    callback = f"back:{block}" if block else "cancel"
    return InlineKeyboardMarkup([[InlineKeyboardButton(text, callback_data=callback)]])


async def close_message(
    query: CallbackQuery | None,
    title: str | None = None,
    reopen: str = "turbine:home",
) -> None:
    title = title or f"🛠 *{SETTINGS.name} Bot*"
    try:
        await query.message.delete()
    except BadRequest:
        edit = (
            query.edit_message_text
            if query.message.text
            else query.edit_message_caption
        )
        markup = (
            InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔄 Open Menu", callback_data=reopen)]]
            )
            if reopen
            else None
        )
        try:
            await edit(title, parse_mode="Markdown", reply_markup=markup)
        except BadRequest:
            pass


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    error = context.error
    if any(noise.lower() in str(error).lower() for noise in SETTINGS.noise_filters):
        return

    if isinstance(update, Update):
        if update.edited_message:
            return
        if update.effective_message:
            try:
                await update.effective_message.reply_text(
                    ERROR_REPLY, reply_markup=error_kb()
                )
            except Exception:
                pass

    sentry_sdk.capture_exception(error)
    if is_test_mode():
        traceback.print_exception(error)


def error_handler_noise_filter(record: Any) -> bool:
    msg = record.getMessage()
    return not any(n in msg for n in SETTINGS.noise_filters)


def find_wtg(text: str) -> tuple[str | None, dict[str, Any] | None]:
    prefix = SETTINGS.wtg_prefix.upper()
    match = re.fullmatch(
        rf"(?:{re.escape(prefix)})?([A-Z])(\d{{1,2}})", text.upper().replace(" ", "")
    )
    if not match:
        return None, None
    info = f"{prefix}{match.group(1)}{int(match.group(2)):02d}"
    return info, SETTINGS.content.WTG_MAP.get(info)


def find_task_lists(text: str, limit: int = 10) -> list[int]:
    """Task list numbers closest to a number or name, best first, then in number
    order. Each word counts when it's in a word of the name or close to one, so
    typos still find it."""
    task_lists = getattr(SETTINGS.content, "TASK_LISTS", None) or {}
    q = text.strip().lower()
    if q.isdigit():
        return [int(q)] if int(q) in task_lists else []
    words = re.findall(r"\w+", q)
    scored = []
    for number, name in task_lists.items():
        name_words = re.findall(r"\w+", name.lower())
        score = 0.0
        for w in words:
            best = max(
                (
                    1.0 if w in n else difflib.SequenceMatcher(None, w, n).ratio()
                    for n in name_words
                ),
                default=0.0,
            )
            score += best if best >= 0.75 else 0.0
        if score:
            scored.append((-round(score, 2), number))
    return [number for _, number in sorted(scored)[:limit]]


def get_turbine_tech_assist_content() -> dict[str, dict[str, Any]]:
    content: dict[str, dict[str, Any]] = (
        {"turbine:ioboard": {"type": "folder", "title": "IO Boards"}}
        if getattr(SETTINGS.content, "IO_BOARDS", None)
        else {}
    )

    tree = SETTINGS.content_items or {"nodes": [], "attachments": []}
    attached: dict[Any, Any] = {}
    for a in tree["attachments"]:
        attached.setdefault(a["node_id"], []).append(a)

    for n in sorted(tree["nodes"], key=lambda n: (n["sort_order"], n["id"])):
        parent = n["parent_id"] and f"turbine:content:{n['parent_id']}"
        if n["type"] == "folder":
            item = {
                "type": "folder",
                "title": n["title"],
                "items": [],
                "parent": parent,
            }
        else:
            files = attached.get(n["id"], [])
            paths = [Path(SETTINGS.files_dir) / a["path"] for a in files]
            item = {
                "type": files[0]["type"] if files else "text",
                "title": n["title"],
                "content": n["body"] or "",
                "file": (paths[0] if len(paths) == 1 else paths) or None,
                "file_ids": [a.get("file_id") for a in files],
                "parent": parent,
            }
        content[f"turbine:content:{n['id']}"] = item

    for key, item in list(content.items()):
        if item.get("parent") in content:
            content[item["parent"]]["items"].append(key)

    return dict(sorted(content.items(), key=lambda kv: kv[1]["title"].lower()))


def find_codes(
    query: str, codes: dict[str, dict[str, Any]], limit: int = 5
) -> list[dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return []

    scored: list[tuple[float, dict[str, Any]]] = []
    for c in codes.values():
        cl = str(c["code"]).lower()
        if cl == q:
            continue
        score: float
        if cl.startswith(q):
            score = 300 - (len(cl) - len(q))
        elif q in cl:
            score = 200 - abs(len(cl) - len(q))
        else:
            ratio = difflib.SequenceMatcher(None, q, cl).ratio()
            if ratio < 0.6:
                continue
            score = ratio * 100
        scored.append((score, c))

    scored.sort(key=lambda t: t[0], reverse=True)
    return [c for _, c in scored[:limit]]


def find_parts(
    query: str, parts: list[dict[str, Any]], limit: int = 8
) -> list[dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return []
    words = re.findall(r"\w+", q)

    scored: list[tuple[float, dict[str, Any]]] = []
    for p in parts:
        part_no = p["part_no"].lower()
        stock_no = (p.get("stock_no") or "").lower()
        desc = p["description"].lower()
        hay = f"{desc} {(p.get('location') or '').lower()}"
        if q in (part_no, stock_no):
            return [p]
        if part_no.startswith(q) or (stock_no and stock_no.startswith(q)):
            scored.append((500, p))
            continue
        hits = sum(w in hay for w in words)
        if hits == len(words):
            score = 300 + sum(w in desc for w in words) * 40 - len(desc) / 10
            score -= 50 * sum(a in desc and a not in q for a in SKIPPED_WORDS)
        elif hits:
            score = 100 * hits / len(words) + sum(w in desc for w in words) * 10
        else:
            ratio = difflib.SequenceMatcher(None, q, desc).ratio()
            if ratio < 0.6:
                continue
            score = ratio * 100
        scored.append((score, p))

    scored.sort(key=lambda t: t[0], reverse=True)
    return [p for _, p in scored[:limit]]


async def set_user_roles(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> None:
    assert context.user_data is not None
    uid = int(user_id)
    is_admin = is_owner(uid) or uid in context.bot_data.get(
        "turbine_tech_assist_admins", {}
    )
    context.user_data["is_admin"] = is_admin
    context.user_data["is_approved"] = is_admin or uid in context.bot_data.get(
        "turbine_tech_assist_approved", set()
    )


def user_is_admin(context: ContextTypes.DEFAULT_TYPE) -> bool:
    return context.user_data.get(
        "is_admin", not context.bot_data.get("is_turbine_tech_assist")
    )


def page_count(total: int) -> int:
    return max((total - 1) // PAGE_SIZE + 1, 1)


def nav_row(
    callback_prefix: str, page: int, pages: int
) -> list[list[InlineKeyboardButton]]:
    row = []
    if page > 0:
        row.append(
            InlineKeyboardButton("◀️ Prev", callback_data=f"{callback_prefix}{page - 1}")
        )
    if page < pages - 1:
        row.append(
            InlineKeyboardButton("Next ▶️", callback_data=f"{callback_prefix}{page + 1}")
        )
    return [row] if row else []
