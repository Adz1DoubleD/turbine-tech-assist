"""Pages for everyone: their own Profile and its notifications."""

import html
import time
from importlib.metadata import metadata

from aiohttp import web

from ..actions.accounts import LINK_HOURS
from ..actions.users import (
    MAX_FEEDBACK,
    contribution_totals,
    request_role,
)
from ..db import (
    ALERTS,
    CHANGES,
    account_get,
    alert_choices,
    alert_choices_save,
    feedback_get,
    feedback_read,
    notes_get,
    notes_hide,
    notes_read,
)
from ..settings import SETTINGS
from ..store import DATA
from . import devices
from .core import ACTOR, ADMIN, HOME, OWNER, USER, done, field, form, respond
from .login import email_link

PROJECT = metadata("turbine-tech-assist")
ASK_ADMIN = (
    " data-ask='Ask for admin rights?' data-detail='Admins can add and edit fault "
    "codes, spare parts and library pages, including photos and PDFs. Changes go "
    "live straight away; deletes need approving first.' "
    "data-yes='Ask for Admin Rights' data-post-do='admin'"
)
LINKS = dict(u.split(", ", 1) for u in PROJECT.get_all("Project-URL") or [])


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
                ("You" if by_owner else SETTINGS.name)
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
            ).replace(
                "<button type='submit'>", "<button type='submit' class='quiet small'>"
            )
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
    switches = {"replies": "Feedback Replies", "changes": "Content Changes"}
    if request[OWNER]:
        del switches["replies"]
    current = set((await alert_choices()).get(request[USER], ALERTS))
    if request.method == "POST":
        sent = await request.post()
        do = str(sent.get("do", ""))
        newest = str(sent.get("id", ""))
        if do == "admin" and not request[ADMIN]:
            status = await request_role(request[ACTOR], "admin")
        elif do == "password":
            account = await account_get(user_id=request[USER])
            if not account or not await email_link(request, "reset", account):
                raise done(request, "profile", "⚠️ The link didn't send. Try again.")
            status = f"✅ Link sent to {account['email']}. It works for 1 hour."
        elif do in ("seen", "hide") and newest.isdigit():
            thread = str(sent.get("thread", ""))
            if do == "hide" and thread.isdigit():
                await feedback_read(int(thread), by_owner=False, user_id=request[USER])
            elif do == "hide":
                await notes_hide(request[USER], int(newest))
            group = str(sent.get("group", ""))
            mine = group == "all" and request[OWNER]
            if do == "seen" and group in ("all", "changes") and not mine:
                await notes_read(request[USER], int(newest), changes=True)
            if do == "seen" and group == "all" and not mine:
                await notes_read(request[USER], int(newest), changes=False)
            if do == "seen" and (group in ("account", "people") or mine):
                for n in await notes_get(request[USER]):
                    if n["kind"] not in CHANGES and (n["kind"] == "joined") == (
                        group == "people"
                    ):
                        await notes_hide(request[USER], n["id"])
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
        elif do in switches or do in verbs:
            if do == "changes":
                current = current - CHANGES if current & CHANGES else current | CHANGES
            else:
                current ^= {do}
            await alert_choices_save(request[USER], current)
            on = bool(current & CHANGES) if do == "changes" else do in current
            status = (
                f"ℹ️ {switches.get(do) or f'Content Changes ({do})'}: "
                f"{'on' if on else 'off'}"
            )
        else:
            raise web.HTTPBadRequest(text="Unknown setting.")
        raise done(request, "profile", status)

    account = await account_get(user_id=request[USER])
    rows = [
        row
        for key, label in switches.items()
        for row in [
            (
                key,
                label,
                bool(current & CHANGES) if key == "changes" else key in current,
            )
        ]
        + (
            [(v, name, v in current) for v, name in verbs.items()]
            if key == "changes" and current & CHANGES
            else []
        )
    ]
    new, latest = await notices(request, "profile")
    conversations = len(
        {m["thread"] for m in await feedback_get(user_id=request[USER])}
    )
    contributed = (await contribution_totals())[request[USER]]
    return respond(
        request,
        "Profile",
        "<h1>Profile</h1>"
        + "<div hidden data-unread='"
        + " ".join(f"n{n['id']}" for n in await notes_get(request[USER]))
        + "'></div>"
        + (
            "<div class='heading'><h2>Notifications</h2>"
            + form(
                request,
                f"{home}profile",
                "<input type='hidden' name='do' value='seen'>"
                "<input type='hidden' name='group' value='all'>"
                f"<input type='hidden' name='id' value='{latest}'>",
                "Clear All",
            ).replace(
                "<button type='submit'>", "<button type='submit' class='quiet small'>"
            )
            + "</div>"
            if any("value='replies'" not in card for card in new)
            else "<h2>Notifications</h2>"
            if new
            else ""
        )
        + "".join(new)
        + "<h2>Notify me about…</h2><ul class='list'>"
        + "".join(
            f"<li{' class=under' if key in verbs else ''}><div class='actions'>"
            f"<span class='grow'>{label}</span>"
            f"<span class='muted'>{'On' if on else 'Off'}</span>"
            + form(
                request,
                f"{home}profile",
                f"<input type='hidden' name='do' value='{key}'>",
                "Turn Off" if on else "Turn On",
            ).replace(
                "<button type='submit'>",
                "<button type='submit' class='"
                + ("quiet small'>" if on else "small'>"),
            )
            + "</div></li>"
            for key, label, on in rows
        )
        + "</ul>"
        + await devices.section(request)
        + (
            "<h2>Account</h2><ul class='list'>"
            + "".join(
                (
                    f"<li><a href='{home}{link}'"
                    + (
                        " data-ask='Change your name' data-detail='Once the change "
                        "is approved, it shows everywhere at once.' data-field='Full "
                        "name' data-max='100' data-placeholder='First and last "
                        "name' data-value='"
                        + html.escape(
                            DATA.requests["name"].get(request[USER])
                            or account["name"]
                            or ""
                        )
                        + "' data-yes='Ask to Change'"
                        if link == "profile/name"
                        else " data-ask='Change your password?' data-detail='We&#x27;ll "
                        f"email a link to {html.escape(account['email'])} to choose "
                        "a new password. It works for 1 hour.' data-yes='Send Link' "
                        "data-action='profile' data-post-do='password'"
                        if link == "forgot"
                        else ""
                    )
                    + ">"
                    if link
                    else "<li><span class='gone'>"
                )
                + f"<span class='grow'>{label}"
                + (f"<span class='sub'>{html.escape(sub)}</span>" if sub else "")
                + f"</span><span class='muted'>{html.escape(value)}</span>"
                + ("</a></li>" if link else "</span></li>")
                for row in (
                    (
                        html.escape(account["name"] or "Your name"),
                        "Change",
                        "Waiting for approval: " + DATA.requests["name"][request[USER]]
                        if request[USER] in DATA.requests["name"]
                        else "Shown on your contributions"
                        if request[ADMIN]
                        else "Shown on your feedback and invites",
                        f"users/{request[USER]}" if request[OWNER] else "profile/name",
                    ),
                    ("Password", "Change", "", "forgot"),
                    (
                        "Invite someone",
                        str(
                            sum(
                                i["by"] == request[USER]
                                and time.time() - i["at"] < LINK_HOURS["invite"] * 3600
                                for i in DATA.invites.values()
                            )
                            or ""
                        ),
                        "Send someone a link to join",
                        "invite",
                    ),
                    ("Your feedback", str(conversations), "", "feedback")
                    if conversations or (request[ADMIN] and not request[OWNER])
                    else None,
                    ("Your contributions", str(contributed), "", "contributions")
                    if contributed
                    else None,
                )
                if row
                for label, value, sub, link in [row]
            )
            + (
                ""
                if request[ADMIN]
                else (
                    "<li><span class='gone'>"
                    if request[USER] in DATA.requests["admin"]
                    else f"<li><a href='{home}profile'{ASK_ADMIN}>"
                )
                + "<span class='grow'>Admin rights"
                "<span class='sub'>Help keep everything up to date</span>"
                "</span><span class='muted'>"
                + (
                    "Waiting for approval</span></span></li>"
                    if request[USER] in DATA.requests["admin"]
                    else "Request</span></a></li>"
                )
            )
            + "</ul>"
            if account
            else ""
        )
        + "<h2>Appearance</h2><div class='card picks'>"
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
        + "<h2>Developer</h2><ul class='list'>"
        + "".join(
            f"<li><a href='{html.escape(LINKS[key])}' rel='noopener noreferrer'>"
            f"<span>{label}{sub}</span></a></li>"
            for key, label, sub in (
                (
                    "Homepage",
                    "Source code",
                    f"<span class='sub'>Built with Turbine Tech Assist "
                    f"{html.escape(PROJECT['Version'])}</span>",
                ),
                ("Changelog", "Release notes", ""),
            )
            if LINKS.get(key)
        )
        + "</ul>",
    )


async def notices(
    request: web.Request,
    page: str,
    waiting: dict[str, list[tuple[str, str]]] | None = None,
) -> tuple[list[str], int]:
    """A person's notification cards, folded, each with a ✕ that clears it and
    comes back to page. On the Admin page (page "admin") the owner sees People
    (new users) and Content Changes, with Undo; on Profile ("profile") everyone
    sees the rest, and everyone but the owner sees Content Changes too. waiting
    adds rows that need a decision (text, buttons) to the top of a card, which
    turns it teal; cards just to read are grey. Also returns the newest
    notification's id, for Clear All."""
    home = request.app[HOME]
    user, owner = request[USER], request[OWNER]
    waiting = waiting or {}
    notes = await notes_get(user)
    latest = notes[0]["id"] if notes else 0
    shown = (
        ("people", "changes")
        if page == "admin"
        else ("replies", "account") + (() if owner else ("changes",))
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
                    f"{m['sent_at']:%d %b %H:%M}",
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
                        body.strip() if group != "changes" else "",
                        f"{n['sent_at']:%d %b %H:%M}"
                        + (f" · {html.escape(n['by_name'])}" if n["by_name"] else "")
                        + (
                            f" · <a href='{home}undo/{html.escape(n['undo_ref'])}' "
                            "data-ask='Undo this change?' data-detail='This puts back "
                            "what was there before. If it&#x27;s been changed again "
                            "since, nothing is undone.' data-yes='Undo'>Undo</a>"
                            if n["undo_ref"] and owner
                            else ""
                        ),
                        f"<input type='hidden' name='id' value='{n['id']}'>",
                    )
                    for n in notes
                    if group
                    == (
                        "changes"
                        if n["kind"] in CHANGES
                        else "people"
                        if n["kind"] == "joined"
                        else "account"
                    )
                    for title, _, body in [n["text"].partition("\n")]
                ],
            )
            for group, heading in (
                ("account", "Account"),
                ("people", "People"),
                ("changes", "Content Changes"),
            )
        ),
    ]
    new = [
        notice_card(
            request,
            group,
            heading,
            waiting.get(group, [])
            + [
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
                        "<button type='submit' class='quiet small' aria-label='Clear this one'>",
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
            )
            if not waiting.get(group)
            else None,
            tone="" if group == "replies" or waiting.get(group) else "info",
        )
        for group, heading, rows in groups
        if (rows or waiting.get(group)) and group in shown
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
    (just to read) makes it grey. It opens by itself when the
    page is asked to (?open=key), and its buttons come back to the same place on
    the page."""
    home = request.app[HOME]
    return (
        f"<div class='card notice {tone}' id='n-{key}'>"
        + (
            form(request, f"{home}{clear[0]}", clear[1], "Clear").replace(
                "<button type='submit'>",
                "<button type='submit' class='close' aria-label='Clear all of these'>",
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
