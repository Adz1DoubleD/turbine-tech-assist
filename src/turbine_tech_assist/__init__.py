"""Turbine Tech Assist: a website for wind turbine technicians. Start it, then add
its pages to an aiohttp app with add_web_routes."""

from typing import Any

from turbine_tech_assist.db import close_db, init_turbine_tech_assist_db

from .helpers import is_test_mode
from .settings import ENV_VARS, SETTINGS, setup
from .store import DATA
from .website import add_web_routes

__all__ = [
    "add_web_routes",
    "start_turbine_tech_assist",
    "stop_turbine_tech_assist",
    "turbine_tile",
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

    SETTINGS.owner_id = None
    await init_turbine_tech_assist_db()
    mode = "test mode" if is_test_mode() else "live"
    print(f"🚀 {SETTINGS.name} website ready ({mode})")


def turbine_tile(href: str | None = None) -> dict[str, str]:
    """A tile for a host's home page that opens the site, as
    {"title": ..., "sub": ..., "href": ..., "note": ...}. href defaults to the
    website address, else /turbine-tech-assist/. note is "3 alerts" while things
    wait for the owner, the same count as their badges, else ""."""
    owner = int(SETTINGS.owner_id or 0)
    waiting = (
        DATA.admin_waiting(owner=True)
        + DATA.unread_notes.get(owner, 0)
        + DATA.unseen_replies.get(owner, 0)
    )
    site = (SETTINGS.website_url or "").rstrip("/")
    return {
        "title": SETTINGS.name,
        "sub": "Faults, parts and task lists",
        "href": href or (f"{site}/" if site else "/turbine-tech-assist/"),
        "note": f"{waiting} alert{'s' if waiting != 1 else ''}" if waiting else "",
    }


async def stop_turbine_tech_assist() -> None:
    """Close its database connections."""
    await close_db()
