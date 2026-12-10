"""Admin pages for the boats crews use: the list, adding, changing and removing."""

import html

from aiohttp import web

from ..actions.vessels import (
    DRAFTS,
    MAX_NAME,
    SAIL_HOURS,
    add_vessel,
    change_keel_clearance,
    change_vessel,
    remove_vessel,
)
from ..store import DATA
from .core import ACTOR, HOME, done, field, form, respond
from .manage import admins_only, remove_page


@admins_only
async def vessels(request: web.Request) -> web.Response:
    """Every vessel with its draft, and adding a new one."""
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else {}
    name, draft = str(sent.get("name", "")), str(sent.get("draft", ""))
    sail_time = str(sent.get("sail_time", ""))
    problem = ""
    if sent:
        vessel, status = await add_vessel(request[ACTOR], name, draft, sail_time)
        if vessel:
            raise done(request, "vessels", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    every = DATA.vessels
    return respond(
        request,
        "Vessels",
        "<h1>Vessels</h1>"
        "<p class='muted'>The boats crews use: how deep they sit in the water and "
        "when they sail.</p>"
        + (
            "<ul class='list'>"
            + "".join(
                f"<li><a href='{home}vessels/{v['id']}'><span>"
                f"<b>{html.escape(v['name'])}</b><br>"
                f"<span class='muted'>Draft: {v['draft']:g} m"
                + (
                    f"<br>Sail time: {v['sail_time']}–"
                    f"{(int(v['sail_time'][:2]) + SAIL_HOURS) % 24:02d}"
                    f"{v['sail_time'][2:]}"
                    if v.get("sail_time")
                    else ""
                )
                + "</span></span></a></li>"
                for v in every
            )
            + "</ul>"
            if every
            else "<div class='card'>No vessels yet.</div>"
        )
        + f"<h2>Add a vessel</h2>{problem}<div class='card'>"
        + form(
            request,
            f"{home}vessels",
            field("Name", "name", name, required=True, maxlength=MAX_NAME)
            + field(
                "Draft (m)",
                "draft",
                draft,
                required=True,
                inputmode="decimal",
                placeholder=f"{DRAFTS[0]} to {DRAFTS[1]:g}",
            )
            + field(
                "Sails at (optional)",
                "sail_time",
                sail_time,
                placeholder="06:00",
            ),
            "Add Vessel",
        )
        + "</div><h2>Under the keel</h2><div class='card'>"
        + form(
            request,
            f"{home}vessels/clearance",
            field(
                "Water every vessel needs under its keel at a tidal turbine (m)",
                "clearance",
                f"{DATA.keel_clearance:g}",
                required=True,
                inputmode="decimal",
            ),
            "Save",
        )
        + "</div>",
        back=("admin", "Admin"),
    )


@admins_only
async def keel_clearance(request: web.Request) -> web.Response:
    """Save the water every vessel needs under its keel."""
    sent = await request.post()
    _, status = await change_keel_clearance(str(sent.get("clearance", "")))
    raise done(request, "vessels", status)


@admins_only
async def vessel_edit(request: web.Request) -> web.Response:
    """Change a vessel's name, draft or sail time."""
    home = request.app[HOME]
    vessel = next(
        (v for v in DATA.vessels if str(v["id"]) == request.match_info["id"]),
        None,
    )
    if vessel is None:
        raise web.HTTPNotFound()
    name, draft = vessel["name"], f"{vessel['draft']:g}"
    sail_time = vessel.get("sail_time") or ""
    problem = ""
    if request.method == "POST":
        sent = await request.post()
        name, draft = str(sent.get("name", "")), str(sent.get("draft", ""))
        sail_time = str(sent.get("sail_time", ""))
        saved, status = await change_vessel(vessel, name, draft, sail_time)
        if saved or status.startswith("ℹ️"):
            raise done(request, "vessels", status)
        problem = f"<div class='card note'>{html.escape(status)}</div>"
    return respond(
        request,
        f"Vessel: {vessel['name']}",
        f"<h1>{html.escape(vessel['name'])}</h1>{problem}<div class='card'>"
        + form(
            request,
            f"{home}vessels/{vessel['id']}",
            field("Name", "name", name, required=True, maxlength=MAX_NAME)
            + field(
                "Draft (m)",
                "draft",
                draft,
                required=True,
                inputmode="decimal",
                placeholder=f"{DRAFTS[0]} to {DRAFTS[1]:g}",
            )
            + field(
                "Sails at (optional)",
                "sail_time",
                sail_time,
                placeholder="06:00",
            ),
            "Save",
        )
        + "</div>"
        + f"<a class='button quiet danger' href='{home}vessels/{vessel['id']}/remove'>"
        "Remove</a>",
        back=("vessels", "Vessels"),
    )


@admins_only
async def vessel_delete(request: web.Request) -> web.Response:
    """Remove a vessel after asking, or ask the owner to."""
    vessel = next(
        (v for v in DATA.vessels if str(v["id"]) == request.match_info["id"]),
        None,
    )
    if vessel is None:
        raise web.HTTPNotFound()
    if request.method == "POST":
        raise done(
            request,
            "vessels",
            await remove_vessel(request[ACTOR], vessel),
        )
    return remove_page(
        request,
        vessel["name"],
        f"vessels/{vessel['id']}",
        f"vessels/{vessel['id']}/remove",
    )
