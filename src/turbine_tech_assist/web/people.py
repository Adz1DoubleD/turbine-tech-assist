"""Admin pages for people: the user list, each user, and the owner's requests."""

import html
from collections import Counter
from datetime import datetime
from urllib.parse import quote

from aiohttp import web

from ..actions.deletes import KINDS, decide_delete
from ..actions.undo import undo_change
from ..actions.users import (
    MAX_FEEDBACK,
    ROLE_CHANGES,
    ROLE_LABELS,
    change_role,
    contribution_totals,
    decide_request,
    display_name,
    rename_user,
    role_changes,
    user_role,
)
from ..db import (
    account_emails,
    feedback_add,
    feedback_get,
    feedback_read,
    notes_get,
    user_get,
    users_get,
)
from ..push import push_to
from ..store import DATA
from . import devices
from .account import conversation, notice_card, notices
from .core import ACTOR, HOME, OWNER, USER, ask_button, done, field, form, respond
from .manage import admins_only

SORTS = {
    "role": "Role",
    "name": "Name",
    "contributions": "Contributions",
    "invites": "Invites",
    "login": "Last seen",
}


def owner_only(request: web.Request) -> None:
    """Turn away anyone but the owner."""
    if not request[OWNER]:
        raise web.HTTPForbidden(text="You can't do that.")


@admins_only
async def admin(request: web.Request) -> web.Response:
    """Everything for admins. The owner also answers waiting requests and new
    feedback here."""
    home = request.app[HOME]
    owner = request[OWNER]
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
    people_rows = [
        (
            f"<b>{html.escape(str(name))}</b> {wants}"
            f"<span class='muted'>{html.escape(emails.get(uid, ''))}</span>",
            form(request, f"{home}requests/{kind}/{uid}/approve", "", "Approve")
            + ask_button(
                request,
                f"requests/{kind}/{uid}/deny",
                "Deny",
                f"Deny {DATA.names.get(uid) or asked}'s request?",
                "Deny",
                "They can ask again later.",
                "quiet",
                safe=True,
            ),
        )
        for kind in ("admin", "access", "name")
        for uid, asked in (DATA.requests[kind].items() if owner else [])
        for name, wants in [
            (
                DATA.names.get(uid) or asked,
                f"wants to be called <b>{html.escape(asked)}</b>",
            )
            if kind == "name"
            else (
                asked,
                "wants admin rights" if kind == "admin" else "wants their access back",
            )
        ]
    ]
    delete_rows = [
        (
            f"<b>{html.escape(DATA.names.get(r['user_id'], 'Someone'))}</b> "
            f"wants to delete the {KINDS[r['kind']]}: "
            f"{html.escape(r['label'])}",
            ask_button(
                request,
                f"requests/delete/{r['id']}/approve",
                "Delete",
                f"Delete the {KINDS[r['kind']]}?",
                "Yes, Delete",
                f"{r['label']} is removed for everyone.",
            )
            + ask_button(
                request,
                f"requests/delete/{r['id']}/deny",
                "Keep",
                f"Keep the {KINDS[r['kind']]}?",
                "Keep",
                f"{DATA.names.get(r['user_id'], 'Someone')}'s request to delete "
                f"{r['label']} is turned down.",
                "quiet",
                safe=True,
            ),
        )
        for r in (DATA.delete_requests.values() if owner else [])
    ]
    feedback_rows = [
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
                "<button type='submit' class='quiet small' aria-label='Mark as read'>",
            ),
        )
        for f in new_feedback
    ]
    waiting = (
        (
            await notices(
                request, "admin", {"people": people_rows, "changes": delete_rows}
            )
        )[0]
        if owner
        else []
    ) + (
        [
            notice_card(
                request,
                "feedback",
                "New Feedback",
                feedback_rows,
                clear=(
                    "profile",
                    "<input type='hidden' name='do' value='seen'>"
                    "<input type='hidden' name='group' value='feedback'>"
                    "<input type='hidden' name='id' value='0'>"
                    "<input type='hidden' name='from' value='admin'>",
                ),
            )
        ]
        if feedback_rows
        else []
    )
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
        + (
            "<div hidden data-unread='"
            + " ".join(f"n{n['id']}" for n in await notes_get(request[USER]))
            + "'></div>"
            if request[OWNER]
            else ""
        )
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
    everyone = await users_get()
    counts = {
        "contributions": await contribution_totals(),
        "invites": Counter(u["invited_by"] for u in everyone if u.get("invited_by")),
    }
    emails = await account_emails()
    inviter = request.query.get("invited_by", "")
    people = [
        u
        for u in everyone
        if (
            not search
            or search in (u["name"] or "").lower()
            or search in emails.get(u["user_id"], "").lower()
        )
        and (not inviter.isdigit() or u.get("invited_by") == int(inviter))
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
        + "".join(
            f"<td><a href='{home}{link}'>{n}</a></td>" if n else "<td>0</td>"
            for key, c in counts.items()
            for n in [c.get(u["user_id"], 0)]
            for link in [
                f"users/{u['user_id']}/contributions"
                if key == "contributions"
                else f"users?invited_by={u['user_id']}"
            ]
        )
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
        + (
            "<p class='muted'>Invited by "
            + html.escape(DATA.names.get(int(inviter)) or inviter)
            + f" · <a href='{home}users'>Show everyone</a></p>"
            if inviter.isdigit()
            else ""
        )
        + f"<form class='search' action='{home}users'>"
        f"<input type='hidden' name='sort' value='{html.escape(sort_by)}'>"
        f"<input type='search' name='q' value='{html.escape(search)}' "
        "placeholder='Search by name or email'><button type='submit'>Search</button>"
        f"</form><p class='muted'>Sort: {sorts}</p><div class='card table'><table>"
        "<tr><th>Name</th><th>Contributions</th><th>Invites</th>"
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
    changes = (
        "<h2>Access</h2><div class='card'><div class='actions'>"
        + "".join(
            ask_button(
                request,
                f"users/{user_id}/{action}",
                ROLE_CHANGES[action][0],
                ROLE_CHANGES[action][1].format(name=name).split("? ")[0] + "?",
                ROLE_CHANGES[action][0],
                ROLE_CHANGES[action][1].format(name=name).partition("? ")[2],
                "danger" if "remove" in action else "",
                safe="remove" not in action,
            )
            for action in role_changes(role)
        )
        + (
            ask_button(
                request,
                f"users/{user_id}/logout",
                "Log Out All Their Devices",
                f"Log out all of {name}'s devices?",
                "Log Out All",
                "They're logged out everywhere straight away, and their "
                "fingerprints and notifications are removed. They can log in "
                "again with their password.",
                "quiet",
                safe=True,
            )
            if DATA.devices.get(user_id)
            else ""
        )
        + "</div></div>"
        if request[OWNER]
        else ""
    )
    seen = f"{user['last_login']:%d %b %Y}" if user.get("last_login") else "never"
    invited_by = user.get("invited_by")
    invites = sum(u.get("invited_by") == user_id for u in await users_get())
    contributed = (await contribution_totals())[user_id]
    return respond(
        request,
        name,
        f"<h1>{html.escape(name)}</h1><ul class='list'>"
        + "".join(
            (f"<li><a href='{home}{link}'>" if link else "<li><span class='gone'>")
            + f"<span class='grow'>{label}</span>"
            f"<span class='muted'>{html.escape(value)}</span>"
            + ("</a></li>" if link else "</span></li>")
            for label, value, link in (
                ("Role", ROLE_LABELS[role], ""),
                ("Email", email or "No website login", ""),
                ("Last seen", seen, ""),
                (
                    "Invited by",
                    DATA.names.get(invited_by) or str(invited_by),
                    f"users/{invited_by}",
                )
                if invited_by
                else ("", "", ""),
                (
                    "Contributions",
                    str(contributed),
                    f"users/{user_id}/contributions" if contributed else "",
                ),
                (
                    "Invites",
                    str(invites),
                    f"users?invited_by={user_id}" if invites else "",
                ),
            )
            if label
        )
        + f"</ul>{changes}"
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
    """The owner gives or removes access or admin rights, renames someone or logs
    them out everywhere. The buttons ask first in a popup."""
    owner_only(request)
    home = request.app[HOME]
    user_id, action = int(request.match_info["id"]), request.match_info["action"]
    user = await user_get(user_id)
    if user is None or action not in (*ROLE_CHANGES, "name", "logout"):
        raise web.HTTPNotFound()
    name = display_name(user) or str(user_id)
    if request.method != "POST":
        raise web.HTTPFound(f"{home}users/{user_id}")
    if action == "logout":
        await devices.forget(user_id, {d["id"] for d in DATA.devices.get(user_id, [])})
        raise done(request, f"users/{user_id}", f"✅ {name} is logged out everywhere.")
    if action == "name":
        new = " ".join(str((await request.post()).get("name", "")).split())[:100]
        if not new:
            raise done(request, f"users/{user_id}", "⚠️ The name can't be blank.")
        if new != name:
            await rename_user(user_id, new)
        raise done(request, f"users/{user_id}", f"✅ Name saved: {new}")
    status = await change_role(action, user_id, name)
    raise done(request, f"users/{user_id}", status)


async def request_decide(request: web.Request) -> web.Response:
    """The owner approves or denies one request."""
    owner_only(request)
    kind, target = request.match_info["kind"], int(request.match_info["id"])
    approve = request.match_info["verdict"] == "approve"
    if kind == "delete":
        status = await decide_delete(target, approve)
    elif kind in DATA.requests:
        message, name = await decide_request(kind, approve, target)
        status = message.format(name=name)
    else:
        raise web.HTTPNotFound()
    raise done(request, "admin", status)


async def undo(request: web.Request) -> web.Response:
    """The owner undoes an admin's change from its notification."""
    owner_only(request)
    ref = request.match_info["ref"]
    status = await undo_change(request[ACTOR], ref)
    raise done(request, "admin", status)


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
