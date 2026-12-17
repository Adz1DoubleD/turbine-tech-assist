"""The weather page: the sea state, wind, lightning risk and tides for any day
this week, laid out by weather-assist so every site shows it the same way."""

from aiohttp import web
from weather_assist import day_buttons, day_from, day_title, weather_html

from . import weather
from .core import HOME, respond
from .settings import SETTINGS


async def forecast(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if not weather.is_enabled():
        raise web.HTTPNotFound()
    day = day_from(request.query.get("day"))
    body = weather_html(
        await weather.get_weather(day=day),
        tomorrow=day == 1,
        cefas_url=weather.cefas_page_url() if SETTINGS.cefas_buoy else None,
    )
    return respond(
        request,
        "Weather",
        f"<h1>Weather {day_title(day)}</h1>"
        + day_buttons(day, f"{home}weather")
        + (body or "<div class='card'>No weather right now.</div>"),
        back=("", "Home"),
    )
