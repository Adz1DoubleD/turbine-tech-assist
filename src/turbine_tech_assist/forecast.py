"""The weather page: the sea state, wind, lightning risk and tides for any day
this week, laid out by weather-assist so every site shows it the same way."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiohttp import web
from weather_assist import DAYS, weather_html

from . import weather
from .core import HOME, respond
from .settings import SETTINGS


async def forecast(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if not weather.is_enabled():
        raise web.HTTPNotFound()
    asked = request.query.get("day", "")
    day = (
        1
        if asked == "tomorrow"
        else int(asked)
        if asked.isdigit() and int(asked) < DAYS
        else 0
    )
    today = datetime.now(ZoneInfo(SETTINGS.timezone)).date()
    body = weather_html(
        await weather.get_weather(day=day),
        tomorrow=day == 1,
        cefas_url=weather.cefas_page_url() if SETTINGS.cefas_buoy else None,
    )
    return respond(
        request,
        "Weather",
        "<h1>Weather "
        + (
            "today"
            if day == 0
            else "tomorrow"
            if day == 1
            else f"on {today + timedelta(days=day):%A}"
        )
        + "</h1><nav class='chips' aria-label='Day'>"
        + "".join(
            f"<a class='chip{' on' if day == d else ''}' href='{home}weather"
            + ("" if d == 0 else "?day=tomorrow" if d == 1 else f"?day={d}")
            + "'"
            + (" aria-current=page" if day == d else "")
            + ">"
            + (
                "Today"
                if d == 0
                else "Tomorrow"
                if d == 1
                else f"{today + timedelta(days=d):%a}"
            )
            + "</a>"
            for d in range(DAYS)
        )
        + "</nav>"
        + (body or "<div class='card'>No weather right now.</div>"),
        back=("", "Home"),
    )
