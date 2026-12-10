"""Turbine Tech Assist: a website for wind turbine technicians. Start it, then add
its pages to an aiohttp app with add_web_routes."""

from types import SimpleNamespace
from typing import Any

from turbine_tech_assist.db import account_get, close_db, init_turbine_tech_assist_db

from .helpers import is_test_mode
from .mail import email_news
from .settings import ENV_VARS, SETTINGS, setup
from .web import add_web_routes

application: Any = None

__all__ = [
    "add_web_routes",
    "start_turbine_tech_assist",
    "stop_turbine_tech_assist",
]


async def start_turbine_tech_assist(env_prefix: str = "", **options: Any) -> Any:
    """Connect to the database, create any missing tables and load everything,
    ready for add_web_routes.

    env_prefix: prefix for its environment variables, such as
    "TURBINE_TECH_ASSIST_" inside a host app.
    options: settings that override the environment, such as owner_email,
    timezone, files_dir or test_mode.
    """
    global application
    setup(env_prefix, **options)
    missing = [
        f"{env_prefix}{ENV_VARS[name]}"
        for name in ("db_url", "secret_key")
        if not vars(SETTINGS)[name]
    ]
    if not (SETTINGS.owner_id or SETTINGS.owner_email):
        missing.append(f"{env_prefix}{ENV_VARS['owner_email']}")
    if missing:
        raise ValueError(
            f"Turbine Tech Assist needs these settings: {', '.join(missing)}"
        )

    application = SimpleNamespace(bot_data={})
    shared: dict[str, Any] = {
        "codes": {},
        "parts": [],
        "io_boards": {},
        "turbine_tech_assist_admins": {},
        "turbine_tech_assist_approved": set(),
        "pending_access_requests": {},
        "pending_admin_requests": {},
        "pending_delete_requests": {},
    }
    for key, default in shared.items():
        application.bot_data.setdefault(key, default)
    await init_turbine_tech_assist_db(application)

    if SETTINGS.owner_email and not SETTINGS.owner_id:
        owner = await account_get(email=str(SETTINGS.owner_email).strip().lower())
        if owner:
            SETTINGS.owner_id = str(owner["user_id"])
    await email_news()
    mode = "test mode" if is_test_mode() else "live"
    print(f"🚀 {SETTINGS.name} website ready ({mode})")
    return application


async def stop_turbine_tech_assist() -> None:
    """Close its database connections."""
    await close_db()
