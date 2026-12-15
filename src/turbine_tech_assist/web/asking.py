"""Pages for asking us something: feedback, access, admin rights or a new name."""

import html
import re

from aiohttp import web

from ..actions.users import MAX_FEEDBACK, request_name, request_role, send_feedback
from ..db import feedback_get, feedback_read
from ..helpers import page_path
from ..store import DATA
from .account import ASK_ADMIN, conversation
from .core import ACTOR, ADMIN, HOME, OWNER, USER, done, field, form, respond


async def name_change(request: web.Request) -> web.Response:
    """Ask the owner to change your name. The owner changes their own on their
    page under Users."""
    home = request.app[HOME]
    if request[OWNER]:
        raise web.HTTPFound(f"{home}users/{request[USER]}")
    new = str((await request.post()).get("name", ""))
    raise done(request, "profile", await request_name(request[ACTOR], new))


async def request_access(request: web.Request) -> web.Response:
    """For someone logged in but not approved: ask the owner for access."""
    status = await request_role(request[ACTOR], "access")
    return respond(
        request,
        "Access requested",
        f"<h1>Access requested</h1><div class='card'>{html.escape(status)}"
        " You'll be able to use the website once you're approved.</div>",
    )


async def feedback(request: web.Request) -> web.Response:
    """Your conversations with the owner, to read and answer, or with ?new the
    form to start one. The owner's replies also show on your Profile page."""
    home = request.app[HOME]
    if request.method == "POST":
        sent = await request.post()
        number = str(sent.get("thread", ""))
        thread = int(number) if number.isdigit() else None
        if thread and sent.get("do") == "read":
            await feedback_read(thread, by_owner=False, user_id=request[USER])
            raise done(request, "feedback", "✅ Marked as read.")
        status = await send_feedback(
            request[ACTOR],
            str(sent.get("message", "")),
            thread,
            str(sent.get("title", "")),
        )
        raise done(request, "feedback", status)
    if "new" in request.query:
        came_from = request.query.get("from", "")
        return respond(
            request,
            "Send Feedback",
            "<h1>Send Feedback</h1><div class='card'>"
            "<p>What would you like to tell us? For example: advice that's "
            "out of date, or a manual that's missing.</p>"
            + form(
                request,
                f"{home}feedback",
                field(
                    "Title",
                    "title",
                    request.query.get("title", "")[:100],
                    required=True,
                    maxlength=100,
                )
                + field(
                    "Message",
                    "message",
                    "",
                    "textarea",
                    maxlength=MAX_FEEDBACK,
                    required=True,
                ),
                "Send",
            )
            + "</div>"
            + (
                ""
                if request[ADMIN]
                else "<p class='muted'>Your admin request is waiting for approval.</p>"
                if request[USER] in DATA.requests["admin"]
                else "<p class='muted'>Rather add things yourself? "
                f"<a href='{home}profile'{ASK_ADMIN}>Ask for admin rights</a></p>"
            ),
            back=(
                came_from,
                next(
                    (
                        n["title"]
                        for n in DATA.content
                        if page_path("library", n) == came_from
                    ),
                    None,
                )
                or {
                    "": "Home",
                    "codes": "Fault Codes",
                    "parts": "Spare Parts",
                    "task-lists": "Task Lists",
                    "search": "Search",
                }.get(came_from.split("?")[0], "Back"),
            )
            if "from" in request.query
            and re.fullmatch(r"[\w\-/?=&.%+ ]*", came_from)
            and not came_from.startswith("/")
            else ("feedback", "Your feedback"),
        )
    threads: dict[int, list] = {}
    for m in await feedback_get(user_id=request[USER]):
        threads.setdefault(m["thread"], []).append(m)
    return respond(
        request,
        "Your feedback",
        "<h1>Your feedback</h1>"
        f"<p><a class='button' href='{home}feedback?new'>Send Feedback</a></p>"
        + (
            "".join(
                conversation(request, messages, "feedback", by_owner=False)
                for messages in sorted(
                    threads.values(), key=lambda t: t[-1]["id"], reverse=True
                )
            )
            if threads
            else "<div class='card'>No feedback sent yet.</div>"
        ),
        back=("profile", "Profile"),
    )
