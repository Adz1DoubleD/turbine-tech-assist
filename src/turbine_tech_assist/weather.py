"""Work weather from the weather-assist package, with the bot's buttons around it."""

from typing import Any

import weather_assist
from telegram import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from turbine_tech_assist.settings import SETTINGS


def is_enabled() -> bool:
    return bool(SETTINGS.cefas_buoy or SETTINGS.windquest_api_key)


def _use_settings() -> None:
    weather_assist.setup(
        cefas_buoy=SETTINGS.cefas_buoy,
        windquest_api_key=SETTINGS.windquest_api_key,
        windquest_api_token=SETTINGS.windquest_api_token,
        windquest_location=SETTINGS.windquest_location,
        timezone=SETTINGS.timezone,
    )


def cefas_page_url() -> str | None:
    """The CEFAS WaveNet page for the buoy in the settings, if there is one."""
    _use_settings()
    return weather_assist.cefas_page_url()


async def get_windquest_service() -> bool:
    """Whether the WindQuest API answers with the configured key and token."""
    _use_settings()
    return await weather_assist.get_windquest_service()


async def weather_block(
    is_tomorrow: bool = False,
    brief: bool = False,
    base: str = "turbine:weather",
    back: tuple[str, str] | None = ("🔙 Back", "turbine:home"),
    close: bool = False,
) -> dict:
    """The work weather (WindQuest and CEFAS) as a block, with "text", "image"
    and "reply_markup".

    base: callback prefix for its Today, Tomorrow and Refresh buttons.
    back: the (label, callback) of a back button, or None for none.
    close: add a ❌ Close button.
    """
    _use_settings()
    text, image = await weather_assist.get_weather(tomorrow=is_tomorrow, brief=brief)

    today, tomorrow = base, f"{base}:tomorrow"
    rows = [
        [
            InlineKeyboardButton(
                "☀️ View Today" if is_tomorrow else "📅 View Tomorrow",
                callback_data=today if is_tomorrow else tomorrow,
            )
        ]
    ]
    page = weather_assist.cefas_page_url()
    if page:
        rows.append([InlineKeyboardButton("🌍 Cefas Wavenet", url=page)])
    rows.append(
        [
            InlineKeyboardButton(
                "🔄 Refresh", callback_data=tomorrow if is_tomorrow else today
            )
        ]
    )
    if back:
        rows.append([InlineKeyboardButton(back[0], callback_data=back[1])])
    if close:
        rows.append([InlineKeyboardButton("❌ Close", callback_data="cancel")])

    return {
        "text": text,
        "image": image,
        "reply_markup": InlineKeyboardMarkup(rows),
        "parse_mode": "Markdown",
    }


async def handle_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    block = await weather_block(is_tomorrow=query.data.endswith(":tomorrow"))
    await _send_block(query, block)


async def _send_block(query: CallbackQuery | None, block: dict[str, Any]) -> None:
    message = query.message

    if block.get("image"):
        try:
            await message.delete()
        except Exception:
            pass
        await message.reply_photo(
            photo=block["image"],
            caption=block["text"],
            parse_mode="Markdown",
            reply_markup=block["reply_markup"],
        )
        return

    text_args = {
        "text": block["text"],
        "reply_markup": block["reply_markup"],
        "parse_mode": block.get("parse_mode", "Markdown"),
        "disable_web_page_preview": True,
    }
    if message.text is not None:
        await query.edit_message_text(**text_args)
        return

    await message.delete()
    await message.reply_text(**text_args)
