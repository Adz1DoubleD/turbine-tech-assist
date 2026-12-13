"""The turbine page: a turbine's or substation's details, position and markings,
and for tidal turbines, when each vessel can reach it today and tomorrow."""

import html
import json
import math
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from aiohttp import web

from .. import weather
from ..actions.tidal import MSL_ESTIMATE, SURGE_SHOWN
from ..actions.vessels import SAIL_HOURS
from ..db import setting_save
from ..helpers import find_wtg
from ..settings import SETTINGS
from ..store import DATA
from ..tides import access_windows
from .core import ADMIN, HOME, done, field, form, respond
from .manage import admins_only
from .site_map import site_map as draw_site_map


async def wtg(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()
    every = DATA.turbines
    wtg, info = find_wtg(text) if text and every else (None, None)
    site_map = await draw_site_map(home, wtg)
    if not text:
        return respond(
            request,
            "Turbine Map",
            f"<h1>Turbine Map</h1><form class='search' action='{home}wtg'>"
            "<input type='search' name='q' aria-label='WTG' placeholder="
            "'Search WTG serials' required autofocus>"
            "<button type='submit'>Search</button></form>"
            + site_map
            + (
                "<h2>Interactive Viewers</h2>"
                + "".join(
                    f"<div class='card split'><span><b>{html.escape(v['name'])}</b>"
                    + "".join(
                        f"<br>{label}: <code>{html.escape(v[key])}</code>"
                        for key, label in (("user", "User"), ("password", "Password"))
                        if v.get(key)
                    )
                    + f"</span><a class='button quiet small' href='{html.escape(v['link'])}'"
                    " target='_blank' rel='noopener'>Open</a></div>"
                    for v in DATA.viewers
                )
                + (
                    "<div class='actions'><a class='button"
                    + (" quiet" if DATA.viewers else "")
                    + f"' href='{home}wtg/viewers'>"
                    + ("Edit" if DATA.viewers else "Add")
                    + "</a></div>"
                    if request[ADMIN]
                    else ""
                )
                if request[ADMIN] or DATA.viewers
                else ""
            ),
            back=("", "Home"),
        )
    search = (
        f"<form class='search' action='{home}wtg'>"
        f"<input type='search' name='q' value='{html.escape(text)}' required>"
        "<button type='submit'>Search</button></form>"
    )
    if not info:
        return respond(
            request,
            f"WTG: {text}",
            search
            + f"<div class='card'>No WTG matches <code>{html.escape(text)}</code>.</div>",
            back=("wtg", "Turbine Map"),
        )
    lat, lon = info.get("latitude"), info.get("longitude")
    bank = info.get("bank_height")
    short = str(wtg)[len(SETTINGS.wtg_prefix) :]
    name = short if short.upper().startswith("OSS") else str(wtg)
    found = (
        f"<div class='card split'><span><b>{html.escape(name)}</b>"
        + "".join(
            f"<br>{label}: <code>{html.escape(str(info[key]))}</code>"
            for key, label in (("serial", "Serial"), ("ip", "IP"))
            if info.get(key)
        )
        + (
            "<br>Position: <code>"
            + " ".join(
                f"{int(abs(v)):02d}° {(abs(v) - int(abs(v))) * 60:06.3f}′{sides[v < 0]}"
                for v, sides in ((lat, "NS"), (lon, "EW"))
            )
            + "</code></span><a class='button quiet small' href='https://www.google.com/"
            f"maps/search/?api=1&amp;query={lat},{lon}' target='_blank' "
            "rel='noopener'>Open in Maps</a>"
            if lat is not None and lon is not None
            else "</span>"
        )
        + "</div>"
        + "".join(
            f"<div class='card'><b>{label}</b></div>"
            for key, label in (
                ("aviation_light", "Aviation light"),
                ("navigation_light", "Navigation light"),
                ("fog_horn", "Fog horn"),
                ("wave_radar", "Wave radar"),
            )
            if info.get(key)
        )
        + (
            f"<div class='card split'><span><b>Tidal:</b> {bank:g} m above Chart "
            "Datum</span>"
            + (
                f"<a class='button quiet small' href='{home}tidal/{html.escape(str(wtg))}'>"
                "Edit</a>"
                if request[ADMIN]
                else ""
            )
            + "</div>"
            if bank is not None
            else ""
        )
    )
    if bank is not None:
        clearance = DATA.keel_clearance
        vessels = DATA.vessels
        datum = MSL_ESTIMATE if DATA.msl_above_cd is None else DATA.msl_above_cd
        nearest = (
            min(
                (p for p in await weather.get_water_levels() if p.levels),
                key=lambda p: (
                    (p.latitude - lat) ** 2
                    + ((p.longitude - lon) * math.cos(math.radians(lat))) ** 2
                ),
                default=None,
            )
            if vessels and lat is not None and lon is not None
            else None
        )
        tides = [] if nearest or not vessels else await weather.get_tides()
        points = (
            [(w.time, w.level + datum) for w in nearest.levels]
            if nearest
            else [(t.time, t.height) for t in tides]
        )
        local = ZoneInfo(SETTINGS.timezone)
        now = datetime.now(local)
        surge = (
            next(
                (w.surge for w in nearest.levels if w.time >= now - timedelta(hours=1)),
                0.0,
            )
            if nearest
            else 0.0
        )
        today = now.date()
        days = []
        for label, day in (("Today", today), ("Tomorrow", today + timedelta(days=1))):
            lines = []
            for v in vessels:
                sail = v.get("sail_time")
                start = datetime.combine(
                    day,
                    time(int(sail[:2]), int(sail[3:])) if sail else time(0),
                    tzinfo=local,
                )
                end = start + timedelta(hours=SAIL_HOURS if sail else 24)
                needed = v["draft"] + clearance + bank
                windows = access_windows(
                    points,
                    needed,
                    max(start, points[0][0]) if points and start < now else start,
                    end,
                    smooth=not nearest,
                )
                lines.append(
                    f"<li><b>{html.escape(v['name'])}</b>"
                    + (f" <span class='muted'>({start:%H:%M})</span>" if sail else "")
                    + "<br>"
                    + (
                        "Tide times not available"
                        if windows is None
                        else "No access"
                        if not windows
                        else ", ".join(f"{a:%H:%M}–{b:%H:%M}" for a, b in windows)
                    )
                    + "</li>"
                )
            days.append(
                f"<h2>Estimated access {label.lower()} · {day:%a %d %b}</h2>"
                + (
                    f"<div class='card'><ul class='plain'>{''.join(lines)}</ul></div>"
                    if lines
                    else "<div class='card'>Add vessels under Admin → Vessels to see "
                    "when each can reach this turbine.</div>"
                )
            )
        found += (
            "".join(days)
            + f"<p class='muted history'>Tide needed = the vessel's draft + "
            f"{clearance:g} m under the keel + the bank height, using "
            + (
                f"WindQuest's hourly water level at {html.escape(nearest.name)}, "
                "storm surge included"
                + (f" (now {surge:+.1f} m)" if abs(surge) >= SURGE_SHOWN else "")
                + f", with mean sea level {datum:g} m above Chart Datum"
                + (" (an estimate)" if DATA.msl_above_cd is None else "")
                if nearest
                else "WindQuest's high and low waters"
                + (
                    f" for {html.escape(tides[0].station)}"
                    if tides and tides[0].station
                    else ""
                )
            )
            + ". A guide for planning, not a substitute for the skipper's own "
            "check.</p>"
        )
    return respond(
        request,
        name,
        search + found + (f"<h2>Site map</h2>{site_map}" if site_map else ""),
        back=("wtg", "Turbine Map"),
    )


@admins_only
async def viewers(request: web.Request) -> web.Response:
    """Change the interactive viewers on the Turbine Map page: each one's name,
    link and login. Clearing a viewer's name and link removes it."""
    home = request.app[HOME]
    rows = [dict(v) for v in DATA.viewers] + [{}]
    problem = ""
    if request.method == "POST":
        sent = await request.post()
        rows = [
            {
                key: str(sent.get(f"{key}{i}", "")).strip()
                for key in ("name", "link", "user", "password")
            }
            for i in range(sum(str(k).startswith("name") for k in sent))
        ]
        kept = [r for r in rows if r["name"] or r["link"]]
        if any(not 0 < len(r["name"]) <= 60 for r in kept):
            problem = "Give each viewer a name of up to 60 characters."
        elif any(not r["link"].startswith(("https://", "http://")) for r in kept):
            problem = "Each link has to start with https://."
        else:
            DATA.viewers = [{k: v for k, v in r.items() if v} for r in kept]
            await setting_save("viewers", json.dumps(DATA.viewers))
            raise done(request, "wtg", "✅ Saved · Interactive Viewers")
    return respond(
        request,
        "Interactive Viewers",
        "<h1>Interactive Viewers</h1>"
        "<p class='muted'>Shown on the Turbine Map page. Clear a viewer's name "
        "and link to remove it.</p>"
        + (f"<div class='card note'>⚠️ {html.escape(problem)}</div>" if problem else "")
        + form(
            request,
            f"{home}wtg/viewers",
            "".join(
                f"<h2>{'Add a viewer' if i == len(rows) - 1 else 'Viewer'}</h2>"
                "<div class='card'>"
                + field("Name", f"name{i}", r.get("name", ""), maxlength=60)
                + field("Link", f"link{i}", r.get("link", ""), kind="url")
                + field("User (optional)", f"user{i}", r.get("user", ""))
                + field("Password (optional)", f"password{i}", r.get("password", ""))
                + "</div>"
                for i, r in enumerate(rows)
            ),
            "Save",
        ),
        back=("wtg", "Turbine Map"),
    )
