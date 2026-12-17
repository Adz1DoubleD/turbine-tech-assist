"""The weather page: the sea state, wind, lightning risk and tides for today or
tomorrow, or the week ahead, laid out by weather-assist so every site shows it
the same way."""

from aiohttp import web
from weather_assist import outlook_html, weather_html

from . import weather
from .core import HOME, respond
from .settings import SETTINGS


async def forecast(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if not weather.is_enabled():
        raise web.HTTPNotFound()
    day = request.query.get("day", "")
    day = day if day in ("tomorrow", "week") else "today"
    if day == "week":
        body = outlook_html(await weather.get_outlook())
    else:
        body = weather_html(
            await weather.get_weather(tomorrow=day == "tomorrow"),
            tomorrow=day == "tomorrow",
            cefas_url=weather.cefas_page_url() if SETTINGS.cefas_buoy else None,
        )
    return respond(
        request,
        "Weather",
        f"<h1>Weather {'this week' if day == 'week' else day}</h1>"
        "<nav class='chips' aria-label='Day'>"
        + "".join(
            f"<a class='chip{' on' if day == d else ''}' href='{home}weather"
            + ("" if d == "today" else f"?day={d}")
            + "'"
            + (" aria-current=page" if day == d else "")
            + f">{label}</a>"
            for d, label in (
                ("today", "Today"),
                ("tomorrow", "Tomorrow"),
                ("week", "Week"),
            )
        )
        + "</nav>"
        + (body or "<div class='card'>No weather right now.</div>"),
        back=("", "Home"),
    )
