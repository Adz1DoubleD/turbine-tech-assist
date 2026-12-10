"""Admin pages for people: the user list, each user, and the owner's requests."""

import html
from datetime import datetime
from urllib.parse import quote, urlencode

from aiohttp import web

from ..actions.accounts import EMAIL, link_token
from ..actions.deletes import KINDS, decide_delete
from ..actions.undo import undo_change
from ..actions.users import (
    ROLE_CHANGES,
    ROLE_LABELS,
    change_role,
    contributions,
    decide_request,
    display_name,
    pending_requests,
    role_changes,
    user_role,
)
from ..db import account_emails, account_get, user_get, user_rename, users_get
from ..mail import send_email
from ..settings import SETTINGS
from ..store import DATA
from .core import ACTOR, HOME, OWNER, done, field, form, respond
from .manage import admins_only

SORTS = {
    "role": "Role",
    "name": "Name",
    "added": "Most added",
    "edits": "Most edits",
    "login": "Last seen",
}


def owner_only(request: web.Request) -> None:
    """Turn away anyone but the owner."""
    if not request[OWNER]:
        raise web.HTTPForbidden(text="Only the owner can do that.")


@admins_only
async def admin(request: web.Request) -> web.Response:
    """Everything for admins. The owner also answers waiting requests here."""
    home = request.app[HOME]
    owner = request[OWNER]
    waiting = [
        "<div class='card'>"
        f"<b>{html.escape(str(name))}</b> wants "
        f"{'admin rights' if kind == 'admin' else 'access'}"
        "<div class='actions'>"
        + form(request, f"{home}requests/{kind}/{uid}/approve", "", "Approve")
        + form(request, f"{home}requests/{kind}/{uid}/deny", "", "Deny").replace(
            "<button type='submit'>", "<button type='submit' class='quiet'>"
        )
        + "</div></div>"
        for uid, name, kind in pending_requests()
    ] + [
        "<div class='card'>"
        f"<b>{html.escape(str(r['name'] or r['user_id']))}</b> wants to delete the "
        f"{KINDS[r['kind']]}: {html.escape(r['label'])}<div class='actions'>"
        + form(
            request, f"{home}requests/delete/{r['id']}/approve", "", "Delete"
        ).replace("<button type='submit'>", "<button type='submit' class='danger'>")
        + form(request, f"{home}requests/delete/{r['id']}/deny", "", "Keep").replace(
            "<button type='submit'>", "<button type='submit' class='quiet'>"
        )
        + "</div></div>"
        for r in DATA.delete_requests.values()
    ]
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
                ("invite", "Invite Someone", owner),
            ],
        ),
        ("Data", [("import", "Import", owner), ("export", "Export", True)]),
    ]
    return respond(
        request,
        "Admin",
        "<h1>Admin</h1>"
        + (
            f"<h2>Requests ({len(waiting)})</h2>" + "".join(waiting)
            if owner and waiting
            else ""
        )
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
    added, edited = contributions()
    emails = await account_emails()
    people = [
        u
        for u in await users_get()
        if not search
        or search in (u["name"] or "").lower()
        or search in emails.get(u["user_id"], "").lower()
    ]
    if sort_by == "added":
        people.sort(key=lambda u: added.get(display_name(u), 0), reverse=True)
    elif sort_by == "edits":
        people.sort(key=lambda u: edited.get(display_name(u), 0), reverse=True)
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
        f"<td>{added.get(display_name(u), 0)}</td>"
        f"<td>{edited.get(display_name(u), 0)}</td>"
        f"<td>{u['last_login'].strftime('%d %b' if u['last_login'].year == datetime.now().year else '%d %b %Y') if u.get('last_login') else 'never'}"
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
        "<tr><th>Name</th><th>Added</th><th>Edits</th><th>Last seen</th></tr>"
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
    added, edited = contributions()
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
        f"Added: {added.get(display_name(user), 0)} · "
        f"Edits: {edited.get(display_name(user), 0)}</div>{changes}"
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
            await user_rename(user_id, new, name)
            if user_id in DATA.admins:
                DATA.admins[user_id] = new
            for item in (
                *DATA.codes.values(),
                *DATA.parts,
                *DATA.vessels,
                *DATA.content,
            ):
                if item.get("added_by") == name:
                    item["added_by"] = new
                for edit in item.get("edits") or []:
                    if edit.get("by") == name:
                        edit["by"] = new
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
    """The owner undoes an admin's change from the link in its alert email."""
    owner_only(request)
    ref = request.match_info["ref"]
    if request.method == "POST":
        status = await undo_change(request[ACTOR], ref)
        raise done(request, "", status)
    return respond(
        request,
        "Undo this change?",
        "<h1>Undo this change?</h1><div class='card'><p>This puts back what was "
        "there before the change in the alert email. If it's been changed again "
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
                f"{SETTINGS.name}{' as an admin' if as_admin else ''}. "
                f"Create your account here:\n\n{link}\n\n"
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
