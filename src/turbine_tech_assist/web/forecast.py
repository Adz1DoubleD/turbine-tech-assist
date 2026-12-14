"""The weather page: the sea state, wind, lightning risk and tides for today or
tomorrow, laid out by weather-assist so every site shows it the same way."""

from aiohttp import web
from weather_assist import weather_html

from .. import weather
from ..settings import SETTINGS
from .core import HOME, respond


async def forecast(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if not weather.is_enabled():
        raise web.HTTPNotFound()
    tomorrow = request.query.get("day") == "tomorrow"
    report = await weather.get_weather(tomorrow=tomorrow)
    body = weather_html(
        report,
        tomorrow=tomorrow,
        cefas_url=weather.cefas_page_url() if SETTINGS.cefas_buoy else None,
    )
    return respond(
        request,
        "Weather",
        f"<h1>Weather {'tomorrow' if tomorrow else 'today'}</h1>"
        f"<nav class='chips' aria-label='Day'>"
        f"<a class='chip{'' if tomorrow else ' on'}' href='{home}weather'"
        f"{'' if tomorrow else ' aria-current=page'}>Today</a>"
        f"<a class='chip{' on' if tomorrow else ''}' href='{home}weather?day=tomorrow'"
        f"{' aria-current=page' if tomorrow else ''}>Tomorrow</a></nav>"
        + (body or "<div class='card'>No weather right now.</div>"),
        back=("", "Home"),
    )
