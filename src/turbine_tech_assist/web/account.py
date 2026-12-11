"""Pages for everyone: sending feedback and their own Profile."""

import html
from urllib.parse import quote

from aiohttp import web

from ..actions.users import MAX_FEEDBACK, request_role, send_feedback
from ..actions.users import contributions as users_contributions
from ..db import (
    STAFF_ALERTS,
    account_get,
    alert_choices,
    alert_choices_save,
    feedback_get,
    feedback_read,
    notes_get,
    notes_hide,
    notes_read,
)
from ..store import DATA
from .core import ACTOR, ADMIN, HOME, OWNER, USER, done, field, form, respond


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
        return respond(
            request,
            "Send Feedback",
            "<h1>Send Feedback</h1><div class='card'>"
            "<p>What would you like to tell the owner? For example: advice that's "
            "out of date, or a manual that's missing.</p>"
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
            back=("profile", "Profile"),
        )
    threads: dict[int, list] = {}
    for m in await feedback_get(user_id=request[USER]):
        threads.setdefault(m["thread"], []).append(m)
    return respond(
        request,
        "Your feedback",
        "<h1>Your feedback</h1>"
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


def conversation(
    request: web.Request, messages: list, action: str, by_owner: bool
) -> str:
    """One feedback conversation as a card: every message in order, the other
    side's unread ones marked New, then a reply box and Mark as Read. by_owner
    is whether the owner is looking (on Admin › Feedback) or the person who
    started it (on their Feedback page, folded to its first message until
    opened, unless there's a new reply); action is the page the forms post to."""
    home = request.app[HOME]
    thread = messages[0]["thread"]
    person = messages[0]["name"] or messages[0]["email"] or "Unknown"
    unread = any(m["from_owner"] != by_owner and not m["read_at"] for m in messages)
    last = messages[-1]
    first = messages[0]["message"]
    title = html.escape(
        messages[0]["title"] or first[:60] + ("…" if len(first) > 60 else "")
    )
    return (
        (
            f"<div class='card thread' id='t{thread}'><p><b>{title}</b></p>"
            if by_owner
            else f"<details class='card thread' id='t{thread}'"
            + (" open" if unread else "")
            + f"><summary>{title}"
            + (" · <span class='new'>New reply</span>" if unread else "")
            + "<span class='gist'>"
            + html.escape(first[:80] + ("…" if len(first) > 80 else ""))
            + f"</span><span class='muted'>Sent {messages[0]['sent_at']:%d %b %Y} · "
            f"{len(messages)} message{'' if len(messages) == 1 else 's'}</span>"
            "</summary>"
        )
        + (
            f"<p class='muted'>{html.escape(person)}"
            + (
                f" · {html.escape(messages[0]['email'])}"
                if messages[0]["name"] and messages[0]["email"]
                else ""
            )
            + "</p>"
            if by_owner
            else ""
        )
        + "".join(
            f"<div class='msg{' owner' if m['from_owner'] else ''}'><b>"
            + html.escape(
                ("You" if by_owner else "Owner")
                if m["from_owner"]
                else (person if by_owner else "You")
            )
            + f"</b> <span class='muted'>{m['sent_at']:%d %b %Y %H:%M}</span>"
            + (
                " · <b>New</b>"
                if m["from_owner"] != by_owner and not m["read_at"]
                else ""
            )
            + "<br>"
            + html.escape(m["message"]).replace("\n", "<br>")
            + "</div>"
            for m in messages
        )
        + (
            "<p class='muted'>"
            + ("Seen." if last["read_at"] else "Not seen yet.")
            + "</p>"
            if last["from_owner"] == by_owner
            else ""
        )
        + form(
            request,
            f"{home}{action}",
            f"<input type='hidden' name='thread' value='{thread}'>"
            + field(
                "Reply",
                "message",
                "",
                "textarea",
                maxlength=MAX_FEEDBACK,
                required=True,
            ),
            "Send Reply",
        )
        + (
            form(
                request,
                f"{home}{action}",
                f"<input type='hidden' name='thread' value='{thread}'>"
                "<input type='hidden' name='do' value='read'>",
                "Mark as Read",
            ).replace("<button type='submit'>", "<button type='submit' class='quiet'>")
            if unread
            else ""
        )
        + ("</div>" if by_owner else "</details>")
    )


async def profile(request: web.Request) -> web.Response:
    """Appearance, which changes to be told about, admin requests and logging
    out."""
    home = request.app[HOME]
    verbs = {"added": "Added", "edited": "Edited", "deleted": "Deleted"}
    current = set(
        (await alert_choices()).get(
            request[USER], STAFF_ALERTS if request[ADMIN] else frozenset()
        )
    )
    if request.method == "POST":
        sent = await request.post()
        do = str(sent.get("do", ""))
        newest = str(sent.get("id", ""))
        if do == "admin" and not request[ADMIN]:
            status = await request_role(request[ACTOR], "admin")
        elif do in ("seen", "hide") and newest.isdigit():
            thread = str(sent.get("thread", ""))
            if do == "hide" and thread.isdigit():
                await feedback_read(int(thread), by_owner=False, user_id=request[USER])
            elif do == "hide":
                await notes_hide(request[USER], int(newest))
            for group, of_changes in (("changes", True), ("other", False)):
                if do == "seen" and sent.get("group") in ("all", group):
                    await notes_read(request[USER], int(newest), changes=of_changes)
            if do == "seen" and sent.get("group") == "replies":
                for thread_id in {
                    m["thread"]
                    for m in await feedback_get(user_id=request[USER])
                    if m["from_owner"] and not m["read_at"]
                }:
                    await feedback_read(
                        thread_id, by_owner=False, user_id=request[USER]
                    )
            on_admin = sent.get("from") == "admin" and request[OWNER]
            if do == "seen" and on_admin and sent.get("group") == "feedback":
                for thread_id in {
                    m["thread"]
                    for m in await feedback_get()
                    if not m["from_owner"] and not m["read_at"]
                }:
                    await feedback_read(thread_id, by_owner=True)
            page = "admin" if sent.get("from") == "admin" else "profile"
            raise web.HTTPFound(f"{home}{page}")
        elif do in verbs:
            current ^= {do}
            await alert_choices_save(request[USER], current)
            status = (
                f"ℹ️ Notifications when something is {do}: "
                f"{'on' if do in current else 'off'}"
            )
        else:
            raise web.HTTPBadRequest(text="Unknown setting.")
        raise done(request, "profile", status)

    account = await account_get(user_id=request[USER])
    choices = {verb: verb in current for verb in verbs}
    new, latest = await notices(request, "profile")
    return respond(
        request,
        "Profile",
        "<h1>Profile</h1>"
        + (
            "<div class='heading'><h2>Notifications</h2>"
            + form(
                request,
                f"{home}profile",
                "<input type='hidden' name='do' value='seen'>"
                "<input type='hidden' name='group' value='all'>"
                f"<input type='hidden' name='id' value='{latest}'>",
                "Clear All",
            ).replace("<button type='submit'>", "<button type='submit' class='quiet'>")
            + "</div>"
            if any("value='replies'" not in card for card in new)
            else "<h2>Notifications</h2>"
            if new
            else ""
        )
        + "".join(new)
        + "<h2>Notify me when something is…</h2><ul class='list'>"
        + "".join(
            "<li><div class='actions' style='padding: 6px 16px; margin: 0'>"
            f"<span style='flex: 1'>{label}</span>"
            f"<span class='muted'>{'On' if choices[verb] else 'Off'}</span>"
            + form(
                request,
                f"{home}profile",
                f"<input type='hidden' name='do' value='{verb}'>",
                "Turn Off" if choices[verb] else "Turn On",
            )
            + "</div></li>"
            for verb, label in verbs.items()
        )
        + "</ul>"
        + "<h2>Feedback</h2><div class='card'><p>Something missing, wrong or out "
        "of date? Tell the owner.</p>"
        f"<a class='button' href='{home}feedback?new'>Send Feedback</a></div>"
        + "<h2>History</h2><ul class='list'>"
        f"<li><a href='{home}feedback'>Your feedback</a></li>"
        + (
            f"<li><a href='{home}contributions'>Your contributions</a></li>"
            if request[ADMIN]
            else ""
        )
        + "</ul>"
        + "<h2>Account</h2><div class='card'>"
        + (
            "<p><b>Name:</b> "
            f"{html.escape(account['name'] or '')}<br>"
            "<span class='muted'>Shown on anything you add, edit or delete. Only the owner can change it.</span></p>"
            "<p><b>Email login:</b> "
            f"{html.escape(account['email'])}"
            + ("" if account["verified"] else " (not confirmed yet)")
            + f"</p><p><a href='{home}forgot'>Change your password</a></p>"
            if account
            else ""
        )
        + (
            ""
            if request[ADMIN]
            else "<p>Want to add and edit codes, parts and the Library? "
            "Ask for admin rights.</p>"
            + form(
                request,
                f"{home}profile",
                "<input type='hidden' name='do' value='admin'>",
                "Request Admin",
            )
        )
        + "</div><h2>Appearance</h2><div class='card picks'>"
        + "".join(
            f"<button type='button' data-pick='{v}' aria-pressed='false' "
            f"onclick=\"setTheme('{v}')\">{label}</button>"
            for v, label in (
                ("light", "Light"),
                ("dark", "Dark"),
                ("auto", "Auto"),
            )
        )
        + "</div><script>(function(){var v='auto';try{v=localStorage.getItem("
        "'theme')||'auto'}catch(e){}document.querySelectorAll('[data-pick]')"
        ".forEach(function(b){b.setAttribute('aria-pressed',b.dataset.pick===v)})"
        "})()</script>"
        + "<div class='logout'>"
        + form(request, f"{home}logout", "", "Log out")
        + "</div>",
    )


async def notices(request: web.Request, page: str) -> tuple[list[str], int]:
    """A person's notification cards, folded, each with a ✕ that clears it and
    comes back to page. On the Admin page (page "admin") the owner sees Content
    Changes, with Undo; on Profile ("profile") everyone sees the rest, and
    everyone but the owner sees Content Changes too. Also returns the newest
    notification's id, for Clear All."""
    home = request.app[HOME]
    user, owner = request[USER], request[OWNER]
    notes = await notes_get(user)
    latest = notes[0]["id"] if notes else 0
    shown = (
        ("changes",)
        if page == "admin"
        else ("replies", "other") + (() if owner else ("changes",))
    )
    groups = [
        (
            "replies",
            "Feedback Replies",
            [
                (
                    f"<a href='{home}feedback#t{m['thread']}'>"
                    + html.escape(
                        m["title"]
                        or m["message"][:80] + ("…" if len(m["message"]) > 80 else "")
                    )
                    + "</a>",
                    "",
                    f"{m['sent_at']:%d %b %H:%M} · Owner",
                    f"<input type='hidden' name='thread' value='{m['thread']}'>"
                    "<input type='hidden' name='id' value='0'>",
                )
                for m in sorted(
                    {
                        m["thread"]: m
                        for m in (
                            await feedback_get(user_id=user)
                            if DATA.unseen_replies.get(user)
                            else []
                        )
                        if m["from_owner"] and not m["read_at"]
                    }.values(),
                    key=lambda m: m["id"],
                    reverse=True,
                )
            ],
        ),
        *(
            (
                group,
                heading,
                [
                    (
                        f"<a href='{home}{n['path']}'>{html.escape(title)}</a>"
                        if n["path"]
                        else html.escape(title),
                        body.strip() if group == "other" else "",
                        f"{n['sent_at']:%d %b %H:%M}"
                        + (f" · {html.escape(n['by_name'])}" if n["by_name"] else "")
                        + (
                            f" · <a href='{home}undo/{html.escape(n['undo_ref'])}'>"
                            "Undo</a>"
                            if n["undo_ref"] and owner
                            else ""
                        ),
                        f"<input type='hidden' name='id' value='{n['id']}'>",
                    )
                    for n in notes
                    if (n["kind"] in STAFF_ALERTS) == (group == "changes")
                    for title, _, body in [n["text"].partition("\n")]
                ],
            )
            for group, heading in (("changes", "Content Changes"), ("other", "Updates"))
        ),
    ]
    new = [
        notice_card(
            request,
            group,
            heading,
            [
                (
                    title
                    + (f"<span class='body'>{html.escape(body)}</span>" if body else "")
                    + f"<span class='muted'>{meta}</span>",
                    form(
                        request,
                        f"{home}profile",
                        "<input type='hidden' name='do' value='hide'>"
                        f"<input type='hidden' name='group' value='{group}'>"
                        f"<input type='hidden' name='from' value='{page}'>{fields}",
                        "✕",
                    ).replace(
                        "<button type='submit'>",
                        "<button type='submit' class='quiet' aria-label='Clear this one'>",
                    ),
                )
                for title, body, meta, fields in rows
            ],
            clear=(
                "profile",
                "<input type='hidden' name='do' value='seen'>"
                f"<input type='hidden' name='group' value='{group}'>"
                f"<input type='hidden' name='id' value='{latest}'>"
                f"<input type='hidden' name='from' value='{page}'>",
            ),
            tone="" if group == "replies" else "info",
        )
        for group, heading, rows in groups
        if rows and group in shown
    ]
    return new, latest


def notice_card(
    request: web.Request,
    key: str,
    heading: str,
    rows: list[tuple[str, str]],
    clear: tuple[str, str] | None = None,
    tone: str = "",
) -> str:
    """One folded notification card, as on Profile and the Admin page: the
    heading with how many, then each row's text with its own buttons on the
    right. clear is the page and hidden fields for a Clear button for the lot.
    The edge is the accent colour for things waiting on someone; tone "info"
    (just to read) makes it grey and "danger" red. It opens by itself when the
    page is asked to (?open=key), and its buttons come back to the same place on
    the page."""
    home = request.app[HOME]
    return (
        f"<div class='card notice {tone}' id='n-{key}'>"
        + (
            form(request, f"{home}{clear[0]}", clear[1], "Clear").replace(
                "<button type='submit'>",
                "<button type='submit' class='quiet close' "
                "aria-label='Clear all of these'>",
            )
            if clear
            else ""
        )
        + "<details"
        + (" open" if request.query.get("open") == key else "")
        + f"><summary>{heading} ({len(rows)})</summary>"
        + "".join(
            f"<div class='change'><div>{main}</div><div class='buttons'>"
            + buttons.replace("<form ", "<form data-keep-place ")
            + "</div></div>"
            for main, buttons in rows
        )
        + "</details></div>"
    )


async def contributions(request: web.Request) -> web.Response:
    """The codes, parts, Library pages and vessels the person added or edited,
    the most recent first, each linking to it."""
    home = request.app[HOME]
    rows = sorted(
        (
            max(
                [str(e.get("at") or "") for e in c["edits"]]
                + [
                    f"{i['added_at']:%Y-%m-%d %H:%M}"
                    if c["added"] and i.get("added_at")
                    else ""
                ]
            ),
            f"<li><a href='{home}{link}'><span>{c['kind']} {html.escape(label)}"
            "<span class='sub'>"
            + " · ".join(
                (
                    [
                        "Added"
                        + (f" {i['added_at']:%Y-%m-%d}" if i.get("added_at") else "")
                    ]
                    if c["added"]
                    else []
                )
                + (
                    [
                        f"Edited {len(c['edits'])} "
                        f"time{'' if len(c['edits']) == 1 else 's'}, last "
                        + html.escape(str(c["edits"][-1].get("at") or ""))
                    ]
                    if c["edits"]
                    else []
                )
            )
            + "</span></span></a></li>",
        )
        for c in users_contributions().get(request[USER], [])
        for i in [c["item"]]
        for label, link in [
            {
                "Fault code": (str(i.get("code")), f"codes/{i['id']}"),
                "Spare part": (
                    f"{i.get('part_no')} {i.get('description')}",
                    f"parts?q={quote(str(i.get('part_no')))}",
                ),
                "Library": (str(i.get("title")), f"library/{i['id']}"),
                "Vessel": (str(i.get("name")), f"vessels/{i['id']}"),
            }[c["kind"]]
        ]
    )
    return respond(
        request,
        "Your contributions",
        "<h1>Your contributions</h1>"
        + (
            "<ul class='list'>" + "".join(row for _, row in reversed(rows)) + "</ul>"
            if rows
            else "<div class='card'>Nothing added or edited yet.</div>"
        ),
        back=("profile", "Profile"),
    )


async def request_access(request: web.Request) -> web.Response:
    """For someone logged in but not approved: ask the owner for access."""
    status = await request_role(request[ACTOR], "access")
    return respond(
        request,
        "Access requested",
        f"<h1>Access requested</h1><div class='card'>{html.escape(status)}"
        " You'll be able to use the website once you're approved.</div>",
    )
