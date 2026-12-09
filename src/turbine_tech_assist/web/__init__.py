"""The Turbine Tech Assist as a website, behind an email and password login."""

from aiohttp import web

from . import account, auth, browse, content, login, manage, people, search, transfers
from . import app as install
from .core import HOME


def add_web_routes(app: web.Application, prefix: str = "/turbine-tech-assist") -> None:
    """Add the Turbine Tech Assist website to a host's aiohttp app, under prefix.

    People log in with an email and password and see it only once the owner has
    approved them.
    """
    prefix = "/" + prefix.strip("/")
    site = web.Application(middlewares=[auth.signed_in], client_max_size=25 * 2**20)
    site[HOME] = prefix + "/"
    site.router.add_get("/", browse.home)
    site.router.add_get("/manifest.webmanifest", install.manifest)
    site.router.add_get("/sw.js", install.service_worker)
    for name in install.ICONS:
        site.router.add_get(f"/{name}", install.icon)
    site.router.add_get("/login", auth.login)
    site.router.add_post("/login", auth.login)
    site.router.add_post("/logout", auth.logout)
    for path, handler in (
        ("/signup", login.signup),
        ("/verify", login.verify),
        ("/forgot", login.forgot),
        ("/reset", login.reset),
        ("/codes/new", manage.code_new),
        ("/codes/{id}/edit", manage.code_edit),
        ("/codes/{id}/remove", manage.code_remove),
        ("/parts/new", manage.part_new),
        ("/parts/{id}/edit", manage.part_edit),
        ("/parts/{id}/remove", manage.part_remove),
        ("/task-lists/new", manage.task_list_new),
        (r"/task-lists/{number:\d{1,4}}/remove", manage.task_list_remove),
        ("/feedback", account.feedback),
        ("/settings", account.settings),
        (r"/users/{id:\d+}/{action}", people.person_change),
        ("/content/new", content.item_new),
        (r"/content/{id:\d+}/edit", content.item_edit),
        (r"/content/{id:\d+}/remove", content.item_remove),
        ("/pending-files", content.files_waiting),
        ("/import", transfers.imports),
        ("/broadcast", people.broadcast),
        (r"/undo/{ref:[a-z_]+:\d+:\d+}", people.undo),
    ):
        site.router.add_get(path, handler)
        site.router.add_post(path, handler)
    site.router.add_post("/request-access", account.request_access)
    site.router.add_get("/users", people.users)
    site.router.add_get(r"/users/{id:\d+}", people.person)
    site.router.add_get("/requests", people.requests)
    site.router.add_get("/export", transfers.exports)
    site.router.add_get("/export/{name}", transfers.export_file)
    site.router.add_post(r"/pending-files/{id:\d+}", content.files_waiting)
    site.router.add_post(
        r"/requests/{kind}/{id:\d+}/{verdict:approve|deny}", people.request_decide
    )
    site.router.add_get("/codes", browse.codes)
    site.router.add_get("/codes/{id}", browse.code)
    site.router.add_get("/parts", browse.parts)
    site.router.add_get("/content/{id}", browse.content_page)
    site.router.add_get("/wtg", browse.wtg)
    site.router.add_get("/task-lists", browse.task_lists)
    site.router.add_get("/search", search.search)
    site.router.add_get("/io", browse.io_boards)
    site.router.add_get("/io/{board}", browse.io_board)
    site.router.add_get("/weather", browse.forecast)
    site.router.add_get("/files/{id}", browse.file)
    site.on_response_prepare.append(auth.headers)

    async def to_home(request: web.Request) -> web.Response:
        raise web.HTTPFound(prefix + "/")

    app.router.add_get(prefix, to_home)
    app.add_subapp(prefix, site)
