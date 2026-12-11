"""Admin pages for people: the user list, each user, and the owner's requests."""

import html
from datetime import datetime
from urllib.parse import quote, urlencode

from aiohttp import web

from ..actions.accounts import EMAIL, link_token
from ..actions.deletes import KINDS, decide_delete
from ..actions.undo import undo_change
from ..actions.users import (
    MAX_FEEDBACK,
    ROLE_CHANGES,
    ROLE_LABELS,
    change_role,
    contributions,
    decide_request,
    display_name,
    role_changes,
    user_role,
)
from ..db import (
    account_emails,
    account_get,
    deletes_count,
    feedback_add,
    feedback_get,
    feedback_read,
    user_get,
    user_rename,
    users_get,
)
from ..mail import send_email
from ..settings import SETTINGS
from ..store import DATA
from .account import conversation, notice_card, notices
from .core import ACTOR, HOME, OWNER, done, field, form, respond
from .manage import admins_only

SORTS = {
    "role": "Role",
    "name": "Name",
    "added": "Most added",
    "edits": "Most edits",
    "deletes": "Most deletes",
    "login": "Last seen",
}


def owner_only(request: web.Request) -> None:
    """Turn away anyone but the owner."""
    if not request[OWNER]:
        raise web.HTTPForbidden(text="Only the owner can do that.")


@admins_only
async def admin(request: web.Request) -> web.Response:
    """Everything for admins. The owner also answers waiting requests and new
    feedback here."""
    home = request.app[HOME]
    owner = request[OWNER]
    quiet = ("<button type='submit'>", "<button type='submit' class='quiet'>")
    new_feedback = sorted(
        {
            m["thread"]: m
            for m in (await feedback_get() if owner and DATA.feedback_unread else [])
            if not m["from_owner"] and not m["read_at"]
        }.values(),
        key=lambda m: m["id"],
        reverse=True,
    )
    emails = await account_emails() if owner and any(DATA.requests.values()) else {}
    cards = [
        (
            "requests",
            "Requests",
            [
                (
                    f"<b>{html.escape(str(name))}</b> {wants}"
                    f"<span class='muted'>{html.escape(emails.get(uid, ''))}</span>",
                    form(request, f"{home}requests/{kind}/{uid}/approve", "", "Approve")
                    + form(
                        request, f"{home}requests/{kind}/{uid}/deny", "", "Deny"
                    ).replace(*quiet),
                )
                for kind, wants in (
                    ("admin", "wants admin rights"),
                    ("access", "wants their access back"),
                )
                for uid, name in (DATA.requests[kind].items() if owner else [])
            ],
            "",
        ),
        (
            "deletes",
            "Delete Requests",
            [
                (
                    f"<b>{html.escape(DATA.names.get(r['user_id'], 'Someone'))}</b> "
                    f"wants to delete the {KINDS[r['kind']]}: "
                    f"{html.escape(r['label'])}",
                    form(
                        request,
                        f"{home}requests/delete/{r['id']}/approve",
                        "",
                        "Delete",
                    ).replace(
                        "<button type='submit'>",
                        "<button type='submit' class='danger'>",
                    )
                    + form(
                        request, f"{home}requests/delete/{r['id']}/deny", "", "Keep"
                    ).replace(*quiet),
                )
                for r in (DATA.delete_requests.values() if owner else [])
            ],
            "danger",
        ),
        (
            "feedback",
            "New Feedback",
            [
                (
                    f"<a href='{home}admin/feedback#t{f['thread']}'>"
                    + html.escape(
                        f["title"]
                        or f["message"][:80] + ("…" if len(f["message"]) > 80 else "")
                    )
                    + f"</a><span class='muted'>{f['sent_at']:%d %b %H:%M} · "
                    + html.escape(f["name"] or f["email"] or "Unknown")
                    + "</span>",
                    form(
                        request,
                        f"{home}admin/feedback",
                        f"<input type='hidden' name='thread' value='{f['thread']}'>"
                        "<input type='hidden' name='do' value='read'>"
                        "<input type='hidden' name='from' value='admin'>",
                        "✕",
                    ).replace(
                        "<button type='submit'>",
                        "<button type='submit' class='quiet' "
                        "aria-label='Mark as read'>",
                    ),
                )
                for f in new_feedback
            ],
            "",
        ),
    ]
    changes = (await notices(request, "admin"))[0] if owner else []
    waiting = [
        notice_card(
            request,
            key,
            heading,
            rows,
            clear=(
                "profile",
                "<input type='hidden' name='do' value='seen'>"
                "<input type='hidden' name='group' value='feedback'>"
                "<input type='hidden' name='id' value='0'>"
                "<input type='hidden' name='from' value='admin'>",
            )
            if key == "feedback"
            else None,
            tone=tone,
        )
        for key, heading, rows, tone in cards
        if rows
    ] + changes
    groups = [
        (
            "Entries",
            [
                ("add", "Add Entry", True),
                ("vessels", f"Vessels ({len(DATA.vessels)})", True),
                (
                    "tidal",
                    "Tidal Turbines ("
                    + str(
                        sum(
                            i.get("bank_height") is not None
                            for i in DATA.turbines.values()
                        )
                    )
                    + ")",
                    True,
                ),
            ],
        ),
        (
            "People",
            [
                ("invite", "Invite Someone", owner),
                ("users", f"Users ({len(await users_get())})", True),
                (
                    "admin/feedback",
                    "Feedback ("
                    + str(
                        len({m["thread"] for m in await feedback_get()}) if owner else 0
                    )
                    + ")",
                    owner,
                ),
            ],
        ),
        (
            "Data",
            [
                ("admin/stats", "Stats", True),
                ("import", "Import", owner),
                ("export", "Export", True),
            ],
        ),
    ]
    return respond(
        request,
        "Admin",
        "<h1>Admin</h1>"
        + ("<h2>Notifications</h2>" if waiting else "")
        + "".join(waiting)
        + "".join(
            (f"<h2>{heading}</h2>" if heading else "")
            + "<ul class='list'>"
            + "".join(
                f"<li><a href='{home}{path}'>{label}</a></li>"
                for path, label, shown in links
                if shown
            )
            + "</ul>"
            for heading, links in groups
            if any(shown for _, _, shown in links)
        ),
    )


@admins_only
async def users(request: web.Request) -> web.Response:
    """Everyone who has used the website, with their role."""
    home = request.app[HOME]
    search = request.query.get("q", "").strip().lower()
    sort_by = request.query.get("sort", "role")
    everything = contributions()
    counts = {
        "added": {p: sum(c["added"] for c in cs) for p, cs in everything.items()},
        "edits": {p: sum(len(c["edits"]) for c in cs) for p, cs in everything.items()},
        "deletes": await deletes_count(),
    }
    emails = await account_emails()
    people = [
        u
        for u in await users_get()
        if not search
        or search in (u["name"] or "").lower()
        or search in emails.get(u["user_id"], "").lower()
    ]
    if sort_by in counts:
        people.sort(key=lambda u: counts[sort_by].get(u["user_id"], 0), reverse=True)
    elif sort_by == "login":
        people.sort(key=lambda u: u.get("last_login") or datetime.min, reverse=True)
    elif sort_by == "name":
        people.sort(key=lambda u: (display_name(u) or "").lower())
    else:
        people.sort(
            key=lambda u: (
                list(ROLE_LABELS).index(user_role(u["user_id"])),
                (display_name(u) or "").lower(),
            )
        )

    rows = "".join(
        f"<tr><td><a href='{home}users/{u['user_id']}'>"
        f"{html.escape(display_name(u) or emails.get(u['user_id']) or 'No name')}"
        "</a><br>"
        f"<span class='muted'>{ROLE_LABELS[user_role(u['user_id'])]}</span>"
        "</td>"
        + "".join(f"<td>{c.get(u['user_id'], 0)}</td>" for c in counts.values())
        + f"<td>{u['last_login'].strftime('%d %b' if u['last_login'].year == datetime.now().year else '%d %b %Y') if u.get('last_login') else 'never'}"
        "</td></tr>"
        for u in people
    )
    sorts = " · ".join(
        f"<b>{label}</b>"
        if key == sort_by
        else f"<a href='{home}users?sort={key}&q={quote(search)}'>{label}</a>"
        for key, label in SORTS.items()
    )
    return respond(
        request,
        "Users",
        f"<h1>Users ({len(people)})</h1>"
        + f"<form class='search' action='{home}users'>"
        f"<input type='hidden' name='sort' value='{html.escape(sort_by)}'>"
        f"<input type='search' name='q' value='{html.escape(search)}' "
        "placeholder='Search by name or email'><button type='submit'>Search</button>"
        f"</form><p class='muted'>Sort: {sorts}</p><div class='card'><table>"
        "<tr><th>Name</th><th>Added</th><th>Edits</th><th>Deletes</th>"
        "<th>Last seen</th></tr>"
        f"{rows}</table></div>",
        back=("admin", "Admin"),
    )


@admins_only
async def person(request: web.Request) -> web.Response:
    """One user: their role, what they've done and, for the owner, what to change."""
    home = request.app[HOME]
    user_id = int(request.match_info["id"])
    user = await user_get(user_id)
    if user is None:
        raise web.HTTPNotFound()
    role = user_role(user_id)
    email = (await account_emails()).get(user_id)
    name = display_name(user) or email or "No name"
    mine = contributions().get(user_id, [])
    changes = (
        "<div class='actions'>"
        + "".join(
            f"<a class='button{' danger' if 'remove' in action else ''}' "
            f"href='{home}users/{user_id}/{action}'>{ROLE_CHANGES[action][0]}</a>"
            for action in role_changes(role)
        )
        + "</div>"
        if request[OWNER]
        else ""
    )
    seen = f"{user['last_login']:%d %b %Y}" if user.get("last_login") else "never"
    return respond(
        request,
        name,
        f"<h1>{html.escape(name)}</h1><div class='card'>"
        f"Role: {ROLE_LABELS[role]}<br>"
        + (
            f"Email: {html.escape(email)}<br>"
            if email
            else "Email: <span class='muted'>No website login</span><br>"
        )
        + f"Last seen: {seen}<br>"
        f"Added: {sum(c['added'] for c in mine)} · "
        f"Edits: {sum(len(c['edits']) for c in mine)} · "
        f"Deletes: {(await deletes_count()).get(user_id, 0)}</div>{changes}"
        + (
            "<h2>Name</h2><div class='card'>"
            + form(
                request,
                f"{home}users/{user_id}/name",
                field("Full name", "name", name, required=True, maxlength=100),
                "Save Name",
            )
            + "</div>"
            if request[OWNER]
            else ""
        ),
        back=("users", "Users"),
    )


async def person_change(request: web.Request) -> web.Response:
    """The owner gives or removes access or admin rights, after a yes."""
    owner_only(request)
    home = request.app[HOME]
    user_id, action = int(request.match_info["id"]), request.match_info["action"]
    user = await user_get(user_id)
    if user is None or action not in (*ROLE_CHANGES, "name"):
        raise web.HTTPNotFound()
    name = display_name(user) or str(user_id)
    if action == "name":
        if request.method != "POST":
            raise web.HTTPFound(f"{home}users/{user_id}")
        new = " ".join(str((await request.post()).get("name", "")).split())[:100]
        if not new:
            raise done(request, f"users/{user_id}", "⚠️ The name can't be blank.")
        if new != name:
            await user_rename(user_id, new)
            DATA.names[user_id] = new
            if user_id in DATA.admins:
                DATA.admins[user_id] = new
        raise done(request, f"users/{user_id}", f"✅ Name saved: {new}")
    if request.method == "POST":
        status = await change_role(action, user_id, name)
        raise done(request, f"users/{user_id}", status)
    label, question = ROLE_CHANGES[action]
    return respond(
        request,
        label,
        f"<h1>{html.escape(label)}</h1><div class='card'>"
        f"<p>{html.escape(question.format(name=name))}</p><div class='actions'>"
        + form(
            request,
            f"{home}users/{user_id}/{action}",
            "",
            f"Yes, {label[0].lower()}{label[1:]}",
        )
        + f"<a class='button quiet' href='{home}users/{user_id}'>Cancel</a>"
        "</div></div>",
    )


async def request_decide(request: web.Request) -> web.Response:
    """The owner approves or denies one request."""
    owner_only(request)
    kind, target = request.match_info["kind"], int(request.match_info["id"])
    approve = request.match_info["verdict"] == "approve"
    if kind == "delete":
        status = await decide_delete(target, approve)
    elif kind in ("access", "admin"):
        message, name = await decide_request(kind, approve, target)
        status = message.format(name=name)
    else:
        raise web.HTTPNotFound()
    raise done(request, "admin", status)


async def undo(request: web.Request) -> web.Response:
    """The owner undoes an admin's change from its notification."""
    owner_only(request)
    ref = request.match_info["ref"]
    if request.method == "POST":
        status = await undo_change(request[ACTOR], ref)
        raise done(request, "admin", status)
    return respond(
        request,
        "Undo this change?",
        "<h1>Undo this change?</h1><div class='card'><p>This puts back what was "
        "there before the change in the notification. If it's been changed again "
        "since, nothing is undone.</p>"
        + form(request, f"{request.app[HOME]}undo/{html.escape(ref)}", "", "Undo")
        + "</div>",
    )


async def invite(request: web.Request) -> web.Response:
    """The owner emails someone a link to make an account, even with an email the
    allowed domains would turn away."""
    owner_only(request)
    home = request.app[HOME]
    sent = await request.post() if request.method == "POST" else {}
    email = str(sent.get("email", "")).strip().lower()
    as_admin = sent.get("admin") == "1"
    problem = ""
    if sent:
        if not EMAIL.fullmatch(email):
            problem = "Enter a valid email address."
        elif await account_get(email=email):
            problem = f"{email} already has an account."
        else:
            proto = request.headers.get("X-Forwarded-Proto", request.scheme)
            link = f"{proto}://{request.host}{home}signup?" + urlencode(
                {"invite": link_token("invite", int(as_admin), email), "email": email}
            )
            ok = await send_email(
                email,
                f"{SETTINGS.name}: You're invited",
                f"Hi,\n\nYou've been invited to "
                f"{SETTINGS.name}{' as an admin' if as_admin else ''}.\n\n"
                f"Create your account: {link}\n\n"
                "The link works for 7 days.",
            )
            raise done(
                request,
                "users",
                f"✉️ Invite sent to {email}{' as an admin' if as_admin else ''}."
                if ok
                else "⚠️ The invite couldn't be sent. Check the email settings.",
            )
    return respond(
        request,
        "Invite",
        "<h1>Invite Someone</h1>"
        + (f"<div class='card note'>{html.escape(problem)}</div>" if problem else "")
        + "<div class='card'>"
        + form(
            request,
            f"{home}invite",
            field("Email", "email", email, "email", required=True)
            + "<label class='check'><input type='checkbox' name='admin' value='1'"
            + (" checked" if as_admin else "")
            + "> Invite as admin</label>",
            "Send Invite",
        )
        + "<p class='muted'>They get a link to make their account, which works for "
        "7 days. It works with any email, even outside the work domain.</p></div>",
        back=("users", "Users"),
    )


async def feedback(request: web.Request) -> web.Response:
    """The owner's feedback conversations: new ones open at the top to answer,
    the rest in a table to open again."""
    owner_only(request)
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
