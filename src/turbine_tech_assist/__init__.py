"""Turbine Tech Assist: a website for wind turbine technicians. Start it, then add
its pages to an aiohttp app with add_web_routes."""

from typing import Any

from turbine_tech_assist.db import account_get, close_db, init_turbine_tech_assist_db

from .helpers import is_test_mode
from .mail import email_news
from .settings import ENV_VARS, SETTINGS, setup
from .web import add_web_routes

__all__ = [
    "add_web_routes",
    "start_turbine_tech_assist",
    "stop_turbine_tech_assist",
]


async def start_turbine_tech_assist(env_prefix: str = "", **options: Any) -> None:
    """Connect to the database, create any missing tables and load everything,
    ready for add_web_routes.

    env_prefix: prefix for its environment variables, such as
    "TURBINE_TECH_ASSIST_" inside a host app.
    options: settings that override the environment, such as owner_email,
    timezone, files_dir or test_mode.
    """
    setup(env_prefix, **options)
    missing = [
        f"{env_prefix}{ENV_VARS[name]}"
        for name in ("db_url", "secret_key")
        if not vars(SETTINGS)[name]
    ]
    if not SETTINGS.owner_email:
        missing.append(f"{env_prefix}{ENV_VARS['owner_email']}")
    if missing:
        raise ValueError(
            f"Turbine Tech Assist needs these settings: {', '.join(missing)}"
        )

    await init_turbine_tech_assist_db()

    owner = await account_get(email=str(SETTINGS.owner_email).strip().lower())
    SETTINGS.owner_id = str(owner["user_id"]) if owner else None
    await email_news()
    mode = "test mode" if is_test_mode() else "live"
    print(f"🚀 {SETTINGS.name} website ready ({mode})")


async def stop_turbine_tech_assist() -> None:
    """Close its database connections."""
    await close_db()
