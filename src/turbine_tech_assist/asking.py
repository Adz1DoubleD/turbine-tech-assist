"""Pages for asking the owner something: a problem or idea about the website,
access back, or a new name."""

import html

from aiohttp import web

from .account import conversation
from .actions.users import MAX_FEEDBACK, request_name, send_feedback
from .actions.users import request_access as ask_for_access
from .core import ACTOR, HOME, OWNER, USER, done, field, form, respond
from .db import feedback_add, feedback_get, feedback_read
from .push import push_to


async def name_change(request: web.Request) -> web.Response:
    """Ask the owner to change your name. The owner changes their own on their
    page under People."""
    home = request.app[HOME]
    if request[OWNER]:
        raise web.HTTPFound(f"{home}users/{request[USER]}")
    new = str((await request.post()).get("name", ""))
    raise done(request, "profile", await request_name(request[ACTOR], new))


async def request_access(request: web.Request) -> web.Response:
    """For someone logged in but not approved: ask the owner for access."""
    status = await ask_for_access(request[ACTOR])
    return respond(
        request,
        "Access requested",
        f"<h1>Access requested</h1><div class='card'>{html.escape(status)}"
        " You'll be able to use the website once you're approved.</div>",
    )


async def feedback(request: web.Request) -> web.Response:
    """Your problems and ideas about the website, as conversations with the
    owner to read and answer, or with ?new the form to start one. The owner's
    replies also show on your Profile page."""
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
        return respond(
            request,
            "Report a Problem or Idea",
            "<h1>Report a Problem or Idea</h1><div class='card'>"
            "<p>Something wrong with the website, or an idea to make it better? "
            "Tell us here.</p>"
            "<p class='muted'>Spotted a mistake in an entry? Edit it directly, and "
            "an admin will approve it.</p>"
            + form(
                request,
                f"{home}feedback",
                field("Title", "title", "", required=True, maxlength=100)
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
            + "</div>",
            back=("feedback", "Problems and Ideas"),
        )
    threads: dict[int, list] = {}
    for m in await feedback_get(user_id=request[USER]):
        threads.setdefault(m["thread"], []).append(m)
    return respond(
        request,
        "Problems and Ideas",
        "<h1>Problems and Ideas</h1>"
        f"<p><a class='button' href='{home}feedback?new'>Report a Problem or Idea</a></p>"
        + (
            "".join(
                conversation(request, messages, "feedback", by_owner=False)
                for messages in sorted(
                    threads.values(), key=lambda t: t[-1]["id"], reverse=True
                )
            )
            if threads
            else "<div class='card'>Nothing sent yet.</div>"
        ),
        back=("profile", "Profile"),
    )


async def owner_feedback(request: web.Request) -> web.Response:
    """The owner's feedback conversations: new ones open at the top to answer,
    the rest in a table to open again."""
    if not request[OWNER]:
        raise web.HTTPForbidden(text="You can't do that.")
    home = request.app[HOME]
    if request.method == "POST":
        sent = await request.post()
        number = str(sent.get("thread", ""))
        messages = await feedback_get(thread_id=int(number)) if number.isdigit() else []
        if messages and sent.get("do") == "read":
            await feedback_read(messages[0]["thread"], by_owner=True)
            if sent.get("from"):
                raise web.HTTPFound(f"{home}admin")
            raise done(request, "admin/feedback", "✅ Marked as read.")
        reply = str(sent.get("message", "")).strip()[:MAX_FEEDBACK]
        if not (reply and messages):
            raise done(request, "admin/feedback", "⚠️ Nothing was sent. Type a reply.")
        first = messages[0]
        await feedback_add(first["user_id"], reply, first["thread"], from_owner=True)
        await push_to(
            "replies",
            [first["user_id"]],
            f"Reply to your feedback: {first['title'] or 'Feedback'}\n{reply}",
            f"feedback#t{first['thread']}",
        )
        raise done(
            request,
            "admin/feedback",
            f"✅ Reply sent. {first['name'] or 'They'} will see it on their "
            "Profile page.",
        )
    threads: dict[int, list] = {}
    for m in await feedback_get():
        threads.setdefault(m["thread"], []).append(m)
    newest = sorted(threads.values(), key=lambda t: t[-1]["id"], reverse=True)
    opening = request.query.get("open", "")
    current = [
        t
        for t in newest
        if str(t[0]["thread"]) == opening
        or any(not m["from_owner"] and not m["read_at"] for m in t)
    ]
    old = [t for t in newest if t not in current]
    more = request.query.get("show", "")
    shown = int(more) if more.isdigit() else 20
    return respond(
        request,
        "Feedback",
        "<h1>Feedback</h1>"
        + "".join(
            conversation(request, t, "admin/feedback", by_owner=True) for t in current
        )
        + (
            ""
            if current
            else f"<div class='card'>No {'new ' if old else ''}feedback.</div>"
        )
        + (
            f"<details class='card' id='read'{' open' if more else ''}>"
            f"<summary>Read ({len(old)})</summary>"
            "<div class='table'><table><tr><th>Last</th><th>From</th>"
            "<th>Title</th><th>Messages</th></tr>"
            + "".join(
                f"<tr><td>{t[-1]['sent_at']:%d %b %Y}</td>"
                f"<td>{html.escape(t[0]['name'] or t[0]['email'] or 'Unknown')}"
                + (
                    f"<br><span class='muted'>{html.escape(t[0]['email'])}</span>"
                    if t[0]["name"] and t[0]["email"]
                    else ""
                )
                + "</td><td>"
                + html.escape(
                    t[0]["title"]
                    or t[0]["message"][:120]
                    + ("…" if len(t[0]["message"]) > 120 else "")
                )
                + f"</td><td><a href='{home}admin/feedback?open={t[0]['thread']}"
                f"#t{t[0]['thread']}'>{len(t)} · Open</a></td></tr>"
                for t in old[:shown]
            )
            + "</table></div>"
            + (
                f"<a href='{home}admin/feedback?show={shown + 20}#read'>"
                "Show 20 more</a>"
                if len(old) > shown
                else ""
            )
            + "</details>"
            if old
            else ""
        ),
        back=("admin", "Admin"),
    )
