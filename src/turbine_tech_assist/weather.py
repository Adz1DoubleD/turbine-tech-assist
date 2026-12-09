"""Work weather from the weather-assist package, using this site's settings."""

from io import BytesIO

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


async def get_weather(tomorrow: bool = False) -> tuple[str, BytesIO | None]:
    """Today's or tomorrow's work weather as text, with the wave chart if any."""
    _use_settings()
    return await weather_assist.get_weather(tomorrow=tomorrow)
