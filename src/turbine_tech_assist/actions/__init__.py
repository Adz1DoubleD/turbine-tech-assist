"""What admins and users can do, shared by the bot and the website.

Each action checks the change, saves it, keeps the loaded data up to date and
sends the same alerts, so the bot and the website follow the same rules. Actions
take the person doing it as any object with id, username and full_name, such as
a Telegram user.
"""

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ..settings import SETTINGS


def actor_name(user: Any) -> str:
    """How a person is named in edit history and alerts: @username, else their name."""
    return f"@{user.username}" if user.username else user.full_name


def local_now() -> datetime:
    """The time now in the Turbine Tech Assist's time zone, without the zone attached."""
    return datetime.now(ZoneInfo(SETTINGS.timezone)).replace(tzinfo=None)
