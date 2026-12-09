"""The Turbine Tech Assist's Telegram screens, starting with the main menu."""

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LoginUrl
from telegram.ext import ContextTypes

from .. import weather
from ..helpers import get_turbine_tech_assist_content
from ..settings import SETTINGS


async def handle_block(context: ContextTypes.DEFAULT_TYPE) -> dict:
    code_count = len(context.bot_data.get("codes", {}))
    part_count = len(context.bot_data.get("parts", []))
    is_turbine_tech_assist = context.bot_data.get("is_turbine_tech_assist")
    admin = context.user_data.get("is_admin", not is_turbine_tech_assist)

    text = f"🛠 *{SETTINGS.name} Bot*\n\nSelect a category:"

    content = get_turbine_tech_assist_content()

    kb = []
    buttons = []

    for cb_data, item in content.items():
        if item.get("parent") or cb_data == "turbine:ioboard":
            continue
        label = item["title"]
        buttons.append(InlineKeyboardButton(label, callback_data=cb_data))

    kb.append(
        [
            InlineKeyboardButton(
                f"🔍 Search {code_count} Fault Codes",
                callback_data="turbine:code_search",
            )
        ]
    )
    kb.append(
        [
            InlineKeyboardButton(
                f"🔍 Search {part_count} Spare Parts",
                callback_data="turbine:parts_search",
            )
        ]
    )
    wtg_count = len(getattr(SETTINGS.content, "WTG_MAP", None) or {})
    if wtg_count:
        kb.append(
            [
                InlineKeyboardButton(
                    f"🔍 Search {wtg_count} WTG Serials",
                    callback_data="turbine:wtg_search",
                )
            ]
        )
    if "turbine:ioboard" in content:
        kb.append(
            [InlineKeyboardButton("🔌 View IO Boards", callback_data="turbine:ioboard")]
        )
    if getattr(SETTINGS.content, "TASK_LISTS", None):
        kb.append(
            [
                InlineKeyboardButton(
                    "🧰 View Task Lists", callback_data="turbine:task_list_menu"
                )
            ]
        )
    if weather.is_enabled() and is_turbine_tech_assist:
        kb.append(
            [InlineKeyboardButton("🌦 View Weather", callback_data="turbine:weather")]
        )
    for i in range(0, len(buttons), 2):
        kb.append(buttons[i : i + 2])
    if SETTINGS.website_url:
        address = SETTINGS.website_url.rstrip("/")
        kb.append(
            [
                InlineKeyboardButton(
                    "🌐 Open Website", login_url=LoginUrl(f"{address}/login")
                )
                if is_turbine_tech_assist
                else InlineKeyboardButton("🌐 Open Website", url=address)
            ]
        )

    admin_panel = InlineKeyboardButton(
        "⚙️ Admin Panel", callback_data="turbine:admin_panel"
    )
    if is_turbine_tech_assist:
        kb.append(
            [
                InlineKeyboardButton("💬 Feedback", callback_data="turbine:feedback"),
                InlineKeyboardButton("👤 Settings", callback_data="turbine:user_panel"),
            ]
        )
    if admin:
        kb.append([admin_panel])

    kb.append([InlineKeyboardButton("❌ Close", callback_data="cancel")])
    return {
        "text": text,
        "reply_markup": InlineKeyboardMarkup(kb),
        "parse_mode": "Markdown",
    }
