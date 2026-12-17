"""Work weather from the weather-assist package, using this site's settings."""

import time
from typing import Any

import weather_assist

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


async def get_weather(tomorrow: bool = False) -> weather_assist.Weather:
    """Today's or tomorrow's work weather, with the wave chart."""
    _use_settings()
    return await weather_assist.get_weather(tomorrow=tomorrow)


async def get_outlook() -> weather_assist.Outlook:
    """The week ahead, a day at a time."""
    _use_settings()
    return await weather_assist.get_outlook()


SAVED: dict[str, tuple[float, list[Any]]] = {}
SAVE_FOR = 3600


async def get_tides() -> list[weather_assist.Tide]:
    """The tide station's high and low waters, asked of WindQuest at most once an
    hour."""
    if time.time() - SAVED.get("tides", (0.0, []))[0] > SAVE_FOR:
        _use_settings()
        tides = await weather_assist.get_tides()
        if tides:
            SAVED["tides"] = (time.time(), tides)
    return list(SAVED.get("tides", (0.0, []))[1])


async def get_water_levels() -> list[weather_assist.WaterPoint]:
    """Each WindQuest location's hourly water level, asked of WindQuest at most
    once an hour."""
    if time.time() - SAVED.get("levels", (0.0, []))[0] > SAVE_FOR:
        _use_settings()
        points = await weather_assist.get_water_levels()
        if points:
            SAVED["levels"] = (time.time(), points)
    return list(SAVED.get("levels", (0.0, []))[1])
