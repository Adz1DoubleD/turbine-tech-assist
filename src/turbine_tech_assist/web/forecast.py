"""The weather page: the sea state, wind, lightning risk and tides for today or
tomorrow, from weather-assist."""

import base64
import html

from aiohttp import web

from .. import weather
from ..actions.tidal import SURGE_SHOWN
from ..settings import SETTINGS
from .core import HOME, respond

LEVELS = {"green": "Within limits", "yellow": "Near the limit", "red": "Over the limit"}


async def forecast(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if not weather.is_enabled():
        raise web.HTTPNotFound()
    tomorrow = request.query.get("day") == "tomorrow"
    report = await weather.get_weather(tomorrow=tomorrow)
    sea, wind = report.sea, report.forecast
    body = (
        "<div class='card note alert "
        + ("red" if any(x.level == "red" for x in wind.lightning) else "yellow")
        + "'><b>Lightning risk</b>"
        + "".join(
            f"<br>{x.level.capitalize()}: {x.start:%H:%M}"
            + (f"–{x.end:%H:%M}" if x.end != x.start else "")
            for x in wind.lightning
        )
        + "</div>"
        if wind is not None and wind.lightning
        else ""
    )
    if sea is not None:
        cefas = (
            "<a class='button quiet' href='"
            + html.escape(weather.cefas_page_url() or "")
            + "' rel='noopener noreferrer'>View on Cefas</a>"
            if SETTINGS.cefas_buoy
            else ""
        )
        body += (
            "<h2>Sea state</h2><div class='card weather'>"
            + (
                "<p class='now'><span>"
                + (
                    f"<b>Now</b> <span class='level {sea.now.level}'>"
                    f"{sea.now.height:.2f} m</span> "
                    + (f"{sea.now.heading} · " if sea.now.heading else "")
                    + f"<span class='muted'>buoy at {sea.now.time:%H:%M}</span>"
                    if sea.now
                    else ""
                )
                + f"</span>{cefas}</p>"
                if sea.now or cefas
                else ""
            )
            + (
                "The wave buoy isn't answering right now."
                if not sea.available
                else "No wave forecast for tomorrow yet."
                if tomorrow and not sea.forecast
                else "No wave readings right now."
                if not (sea.now or sea.forecast)
                else (
                    "<div class='table'><table><tr><th>Time</th><th>Waves</th>"
                    "<th>From</th></tr>"
                    + "".join(
                        f"<tr><td>{x.time:%H:%M}</td><td><span class='level "
                        f"{x.level}'>{x.height:.2f} m</span></td>"
                        f"<td>{x.heading or ''}</td></tr>"
                        for x in sea.forecast
                    )
                    + "</table></div>"
                    if sea.forecast
                    else ""
                )
            )
        )
        body += (
            "<img src='data:image/png;base64,"
            + base64.b64encode(sea.chart).decode()
            + "' alt='Wave height chart from the buoy'>"
            if sea.chart
            else ""
        ) + "</div>"
    if wind is not None:
        body += (
            "<h2>Wind"
            + (f" · {html.escape(wind.location)}" if wind.location else "")
            + "</h2><div class='card weather'>"
            + (
                "WindQuest isn't answering right now."
                if not wind.available
                else "No wind forecast for this time."
                if not wind.hours
                else "<div class='table'><table><tr><th>Time</th><th>Wind</th>"
                "<th>Gust</th><th>From</th></tr>"
                + "".join(
                    f"<tr><td>{h.time:%H:%M}</td><td><span class='level {h.level}'>"
                    f"{h.speed:.1f} m/s</span></td><td>{h.gust:.1f} m/s</td>"
                    f"<td>{html.escape(h.direction)}</td></tr>"
                    for h in wind.hours
                )
                + "</table></div>"
            )
            + "</div>"
        )
        if wind.tides:
            body += (
                "<h2>Tides"
                + (
                    f" · {html.escape(wind.tides[0].station)}"
                    if wind.tides[0].station
                    else ""
                )
                + "</h2><div class='card'><ul class='plain'>"
                + "".join(
                    f"<li><b>{t.kind} water</b> {t.time:%H:%M} · {t.height:.1f} m"
                    + (
                        f" <span class='muted'>· surge {t.surge:+.1f} m</span>"
                        if t.surge is not None and abs(t.surge) >= SURGE_SHOWN
                        else ""
                    )
                    + "</li>"
                    for t in wind.tides
                )
                + "</ul></div>"
            )
    if "level " in body:
        body += (
            "<p class='muted history key'>"
            + " ".join(
                f"<span class='level {level}'>{label}</span>"
                for level, label in LEVELS.items()
            )
            + "</p>"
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
