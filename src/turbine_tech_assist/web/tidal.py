"""Admin pages for tidal turbines: the list with each bank height, adding one,
changing its height and making it not tidal."""

import html

from aiohttp import web

from ..actions.tidal import BANKS, MSL_ESTIMATE, set_bank_height, set_datum
from ..helpers import find_wtg
from ..store import DATA
from .core import HOME, done, field, form, respond
from .manage import admins_only

ABOUT = (
    "<p class='muted'>Turbines on or by the sandbank, where vessels can only get "
    "in near high water. The bank height is how far the seabed there stands above "
    "Chart Datum, in metres (negative when it's below). Each tidal turbine's page "
    "shows when each vessel can reach it today and tomorrow.</p>"
)


@admins_only
async def tidal(request: web.Request) -> web.Response:
    """Every tidal turbine with its bank height, and adding one."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else {}
    wtg, bank = str(sent.get("wtg", "")), str(sent.get("bank_height", ""))
    problem = ""
    if sent:
        saved, status = await set_bank_height(wtg, bank)
        if saved:
            raise done(request, "tidal", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    every = sorted(
        (name, info["bank_height"])
        for name, info in DATA.turbines.items()
        if info.get("bank_height") is not None
    )
    return respond(
        request,
        "Tidal Turbines",
        "<h1>Tidal Turbines</h1>"
        + ABOUT
        + (
            "<ul class='list'>"
            + "".join(
                f"<li><a href='{home}tidal/{html.escape(name)}'><span>"
                f"<b>{html.escape(name)}</b><br>"
                f"<span class='muted'>Bank: {height:g} m</span></span></a></li>"
                for name, height in every
            )
            + "</ul>"
            if every
            else "<div class='card'>No tidal turbines yet.</div>"
        )
        + f"<h2>Add a tidal turbine</h2>{problem}<div class='card'>"
        + form(
            request,
            f"{home}tidal",
            field("Turbine", "wtg", wtg, required=True, placeholder="D20")
            + field(
                "Bank height (m)",
                "bank_height",
                bank,
                required=True,
                inputmode="decimal",
                placeholder=f"{BANKS[0]:g} to {BANKS[1]:g}",
            ),
            "Add",
        )
        + "</div><h2>Mean sea level</h2><div class='card'>"
        + form(
            request,
            f"{home}tidal/datum",
            field(
                "Mean sea level above Chart Datum at the farm (m)",
                "datum",
                f"{MSL_ESTIMATE if DATA.msl_above_cd is None else DATA.msl_above_cd:g}",
                required=True,
                inputmode="decimal",
            ),
            "Save",
        )
        + "<p class='muted history'>"
        + (
            f"This is an estimate ({MSL_ESTIMATE:g} m, from comparing WindQuest's "
            "levels with Ramsgate). Check it against the Admiralty chart or tide "
            "tables, then save the right figure. "
            if DATA.msl_above_cd is None
            else ""
        )
        + "WindQuest's water levels at the farm are measured from mean sea level; "
        "this turns them into heights above Chart Datum, like the bank heights.</p>"
        "</div>",
        back=("admin", "Admin"),
    )


@admins_only
async def datum(request: web.Request) -> web.Response:
    """Save how far mean sea level is above Chart Datum at the farm."""
    _, status = await set_datum(str((await request.post()).get("datum", "")))
    raise done(request, "tidal", status)


@admins_only
async def tidal_edit(request: web.Request) -> web.Response:
    """Change a tidal turbine's bank height, or make it not tidal."""
    home = request.app[HOME]
    wtg, info = find_wtg(request.match_info["wtg"])
    if not info or info.get("bank_height") is None:
        raise web.HTTPNotFound()
    bank = f"{info['bank_height']:g}"
    problem = ""
    if request.method == "POST":
        bank = str((await request.post()).get("bank_height", ""))
        saved, status = await set_bank_height(str(wtg), bank)
        if saved or status.startswith("ℹ️"):
            raise done(request, "tidal", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        f"Tidal Turbine: {wtg}",
        f"<h1>{html.escape(str(wtg))}</h1>{problem}<div class='card'>"
        + form(
            request,
            f"{home}tidal/{html.escape(str(wtg))}",
            field(
                "Bank height (m)",
                "bank_height",
                bank,
                required=True,
                inputmode="decimal",
                placeholder=f"{BANKS[0]:g} to {BANKS[1]:g}",
            ),
            "Save",
        )
        + "</div>"
        + form(
            request,
            f"{home}tidal/{html.escape(str(wtg))}",
            "<input type='hidden' name='bank_height' value=''>",
            "Not tidal",
        ).replace(
            "<button type='submit'>", "<button type='submit' class='quiet danger'>"
        ),
        back=("tidal", "Tidal Turbines"),
    )
