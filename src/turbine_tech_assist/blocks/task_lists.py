"""Task lists: a menu to search them, see all of them, and (admins) add or delete one."""

import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from ..actions.task_lists import add_task_list, check_task_list, remove_task_list
from ..helpers import escape_markdown, find_task_lists, is_owner
from ..settings import SETTINGS

TO_MENU = InlineKeyboardButton("🔙 Back", callback_data="turbine:task_list_menu")
CANCEL = InlineKeyboardButton("❌ Cancel", callback_data="turbine:task_list_menu")
NO = InlineKeyboardButton("❌ No, Cancel", callback_data="turbine:task_list_menu")


async def show(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str, kb: list[list]
) -> None:
    """Show a screen: edit the pressed message, or the last one after typing."""
    assert context.user_data is not None
    markup = InlineKeyboardMarkup(kb)
    if update.callback_query:
        await update.callback_query.edit_message_text(
            text, parse_mode="Markdown", reply_markup=markup
        )
    else:
        await context.bot.edit_message_text(
            chat_id=update.effective_chat.id,
            message_id=context.user_data.get("last_msg_id"),
            text=text,
            parse_mode="Markdown",
            reply_markup=markup,
        )


async def button_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE, status: str | None = None
) -> None:
    """The Task Lists menu: search, see all, and for admins add and delete."""
    assert context.user_data is not None
    context.user_data["state"] = None
    kb = [
        [
            InlineKeyboardButton(
                "🔍 Search Task Lists", callback_data="turbine:task_list_search"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 All Task Lists", callback_data="turbine:task_list_all"
            )
        ],
    ]
    if context.user_data.get(
        "is_admin", not context.bot_data.get("is_turbine_tech_assist")
    ):
        kb.append(
            [
                InlineKeyboardButton(
                    "➕ Add Task List", callback_data="turbine:task_list_add"
                ),
                InlineKeyboardButton(
                    "🗑 Delete Task List", callback_data="turbine:task_list_del"
                ),
            ]
        )
    kb.append([InlineKeyboardButton("🔙 Back", callback_data="turbine:home")])
    await show(
        update,
        context,
        (f"{status}\n\n" if status else "") + "🧰 *Task Lists*\n\nSelect an option:",
        kb,
    )


async def button_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    context.user_data["state"] = "turbine:task_list_search"
    context.user_data["last_msg_id"] = update.callback_query.message.message_id
    await show(
        update,
        context,
        "🔍 *Search Task Lists*\n\nEnter a task list number or name:",
        [[TO_MENU]],
    )


async def handle_search(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> None:
    assert context.user_data is not None
    context.user_data["state"] = None
    found = find_task_lists(text)
    response = (
        f"🧰 *Task Lists:* {escape_markdown(text)}\n\n"
        + "\n".join(
            f"`{n}` {escape_markdown(SETTINGS.content.TASK_LISTS[n])}" for n in found
        )
        if found
        else f"⚠️ *No Task Lists Found*\n\nNo results for: `{escape_markdown(text)}`"
    )
    await show(
        update,
        context,
        response,
        [
            [
                InlineKeyboardButton(
                    "🔍 Search Again", callback_data="turbine:task_list_search"
                )
            ],
            [TO_MENU],
        ],
    )


async def button_all(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    context.user_data["state"] = None
    lines = [
        f"`{n}` {escape_markdown(name)}"
        for n, name in SETTINGS.content.TASK_LISTS.items()
    ]
    text = "📋 *All Task Lists*\n\n" + (
        "\n".join(lines) or "There are no task lists yet."
    )
    while len(text) > 4000:
        lines.pop()
        text = "📋 *All Task Lists*\n\n" + "\n".join(lines) + "\n…more on the website."
    await show(update, context, text, [[TO_MENU]])


async def button_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    context.user_data["state"] = "turbine:task_list_add"
    context.user_data["last_msg_id"] = update.callback_query.message.message_id
    await show(
        update,
        context,
        "➕ *Add Task List*\n\nSend the new task list's number and name, "
        "e.g. `81 Lifting Gear`",
        [[CANCEL]],
    )


async def handle_add(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> None:
    assert context.user_data is not None
    match = re.fullmatch(r"\s*(\d+)\s*[-–:.]?\s*(.*)", text, re.S)
    number, name = check_task_list(*(match.groups() if match else ("", text)))
    if number is None:
        await show(
            update,
            context,
            f"➕ *Add Task List*\n\n{escape_markdown(name)}\n\nSend the number and "
            "name, e.g. `81 Lifting Gear`",
            [[CANCEL]],
        )
        return
    context.user_data["state"] = None
    context.user_data["task_list_draft"] = (number, name)
    await show(
        update,
        context,
        f"⚠️ *Are you sure?*\n\nAdd `{number}` {escape_markdown(name)}",
        [
            [
                NO,
                InlineKeyboardButton(
                    "✅ Yes, Add", callback_data="turbine:task_list_add_yes"
                ),
            ]
        ],
    )


async def button_add_yes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    draft = context.user_data.pop("task_list_draft", None)
    if draft is None:
        await button_menu(update, context)
        return
    _, status = await add_task_list(
        update.callback_query.from_user, str(draft[0]), draft[1]
    )
    await button_menu(update, context, escape_markdown(status))


async def button_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    context.user_data["state"] = "turbine:task_list_delete"
    context.user_data["last_msg_id"] = update.callback_query.message.message_id
    await show(
        update,
        context,
        "🗑 *Delete Task List*\n\nSend the task list's number:",
        [[CANCEL]],
    )


async def handle_delete(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> None:
    assert context.user_data is not None
    number = int(text.strip()) if text.strip().isdigit() else None
    name = SETTINGS.content.TASK_LISTS.get(number) if number is not None else None
    if name is None:
        await show(
            update,
            context,
            "🗑 *Delete Task List*\n\nThere's no task list "
            f"`{escape_markdown(text.strip()[:10])}`. Send the task list's number:",
            [[CANCEL]],
        )
        return
    context.user_data["state"] = None
    owner = is_owner(update.effective_user.id)
    await show(
        update,
        context,
        f"⚠️ *Are you sure?*\n\nDelete `{number}` {escape_markdown(name)}"
        + ("" if owner else "\n\nThe owner has to approve it before it's removed."),
        [
            [
                NO,
                InlineKeyboardButton(
                    "✅ Yes, Delete" if owner else "✅ Yes, Ask the Owner",
                    callback_data=f"turbine:task_list_del_yes:{number}",
                ),
            ]
        ],
    )


async def button_delete_yes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    assert context.user_data is not None
    number = int(update.callback_query.data.split(":")[2])
    status = await remove_task_list(
        context.bot_data, update.callback_query.from_user, number
    )
    await button_menu(update, context, escape_markdown(status))
