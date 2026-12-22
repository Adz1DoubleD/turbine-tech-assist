"""The Turbine Tech Assist as a website, behind an email and password login."""

from aiohttp import web

from . import (
    account,
    approving,
    asking,
    auth,
    browse,
    content,
    contributions,
    devices,
    forecast,
    live_vessels,
    login,
    manage,
    passkeys,
    people,
    search,
    site_map,
    stats,
    tidal,
    transfers,
    turbines,
    vessels,
)
from . import app as install
from .core import HOME


def add_web_routes(
    app: web.Application,
    prefix: str = "/turbine-tech-assist",
    domain: str | None = None,
) -> None:
    """Add the Turbine Tech Assist website to a host's aiohttp app, under prefix,
    or with domain, at the root of that domain (prefix is then not used). Add it
    before the host's own routes, so the domain's requests reach the site first.

    People log in with an email and password and see it only once the owner has
    approved them.
    """
    prefix = "" if domain else "/" + prefix.strip("/")
    site = web.Application(middlewares=[auth.signed_in], client_max_size=25 * 2**20)
    site[HOME] = prefix + "/"
    site.router.add_get("/", browse.home)
    site.router.add_get("/manifest.webmanifest", install.manifest)
    site.router.add_get("/sw.js", install.service_worker)
    site.router.add_get("/push.js", install.push_script)
    site.router.add_post("/push", install.push_phone)
    site.router.add_get(r"/open/{id:\d+}", install.open_note)
    for name in (*install.ICONS, *install.MAP_FILES):
        site.router.add_get(f"/{name}", install.icon)
    site.router.add_get("/login", auth.login)
    site.router.add_post("/login", auth.login)
    site.router.add_post("/logout", auth.logout)
    site.router.add_post("/tidal/datum", tidal.datum)
    site.router.add_get("/windfarms.json", site_map.windfarms_file)
    for path, handler in (
        ("/signup", login.signup),
        ("/verify", login.verify),
        ("/forgot", login.forgot),
        ("/reset", login.reset),
        ("/codes/new", manage.code_new),
        ("/codes/{id}/edit", manage.code_edit),
        ("/parts/new", manage.part_new),
        ("/parts/{id}/edit", manage.part_edit),
        ("/task-lists/new", manage.task_list_new),
        (r"/task-lists/{number:\d{1,4}}/edit", manage.task_list_edit),
        ("/feedback", asking.feedback),
        ("/profile", account.profile),
        (r"/users/{id:\d+}/contributions", contributions.contributions),
        (r"/users/{id:\d+}/{action}", people.person_change),
        ("/library/new", content.item_new),
        (r"/library/{id:\d+}/edit", content.item_edit),
        (r"/library/{id:\d+}/move", content.item_move),
        ("/import", transfers.imports),
        ("/invite", login.invite),
        ("/admin/feedback", asking.owner_feedback),
        ("/vessels", vessels.vessels),
        ("/wtg/viewers", turbines.viewers),
        ("/tidal", tidal.tidal),
        (r"/tidal/{wtg}", tidal.tidal_edit),
        (r"/vessels/{id:\d+(?:-[a-z0-9-]*)?}", vessels.vessel_edit),
    ):
        site.router.add_get(path, handler)
        site.router.add_post(path, handler)
    site.router.add_post("/request-access", asking.request_access)
    for path, handler in (
        ("/codes/{id}/remove", manage.code_remove),
        ("/parts/{id}/remove", manage.part_remove),
        (r"/task-lists/{number:\d{1,4}}/remove", manage.task_list_remove),
        ("/profile/name", asking.name_change),
        (r"/library/{id:\d+}/remove", content.item_remove),
        (r"/undo/{ref:[a-z_]+:\d+:\d+}", people.undo),
        ("/approvals/approve", approving.approve),
        ("/approvals/decline", approving.decline),
        ("/approvals/withdraw", approving.withdraw),
        (r"/vessels/{id:\d+}/remove", vessels.vessel_delete),
        ("/devices/{id}/rename", devices.rename),
        ("/devices/{id}/remove", devices.remove),
    ):
        site.router.add_post(path, handler)
    site.router.add_post("/passkey/login/options", passkeys.login_options)
    site.router.add_post("/passkey/login", passkeys.login)
    site.router.add_post("/passkey/register/options", passkeys.register_options)
    site.router.add_post("/passkey/register", passkeys.register)
    site.router.add_post("/passkey/remove", passkeys.remove)
    site.router.add_post("/vessels/clearance", vessels.keel_clearance)
    site.router.add_get("/add", manage.add_entry)
    site.router.add_get("/waiting", approving.submissions)
    site.router.add_get("/admin", people.admin)
    site.router.add_get("/admin/stats", stats.stats)
    site.router.add_get("/contributions", contributions.contributions)
    site.router.add_get("/users", people.users)
    site.router.add_get(r"/users/{id:\d+}", people.person)
    site.router.add_get("/export", transfers.exports)
    site.router.add_get("/export/{name}", transfers.export_file)
    site.router.add_post(
        r"/requests/{kind}/{id:\d+}/{verdict:approve|deny}", people.request_decide
    )
    site.router.add_get("/codes", browse.codes)
    site.router.add_get("/codes/{id:.+}", browse.code)
    site.router.add_get("/parts", browse.parts)
    site.router.add_get("/library", browse.content_page)
    site.router.add_get("/library/{id:.*}", browse.content_page)
    site.router.add_get("/wtg", turbines.wtg)
    site.router.add_get("/task-lists", browse.task_lists)
    site.router.add_get("/search", search.search)
    site.router.add_get("/weather", forecast.forecast)
    site.router.add_get("/live-vessels", live_vessels.live_vessels)
    site.router.add_get("/files/{id}", browse.file)
    site.on_response_prepare.append(auth.headers)
    if domain:
        app.add_domain(domain, site)
        return

    async def to_home(request: web.Request) -> web.Response:
        raise web.HTTPFound(prefix + "/")

    app.router.add_get(prefix, to_home)
    app.add_subapp(prefix, site)
