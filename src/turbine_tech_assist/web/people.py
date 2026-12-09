"""Admin pages for people: the user list, each user, and the owner's requests."""

import html
from datetime import datetime
from urllib.parse import quote

from aiohttp import web

from ..actions.deletes import KINDS, decide_delete
from ..actions.undo import undo_change
from ..actions.users import (
    NOTIFY_HELP,
    ROLE_BADGES,
    ROLE_CHANGES,
    ROLE_LABELS,
    change_role,
    contributions,
    decide_request,
    display_name,
    flip_notify,
    notify_switches,
    pending_requests,
    role_changes,
    user_role,
)
from ..db import user_get, users_get
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from .core import ACTOR, HOME, OWNER, bot_data, done, field, form, respond
from .manage import admins_only

SORTS = {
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
async def users(request: web.Request) -> web.Response:
    """Everyone who has used the bot or the website, with their role."""
    home = request.app[HOME]
    data = bot_data()
    search = request.query.get("q", "").strip().lower().lstrip("@")
    sort_by = request.query.get("sort", "name")
    added, edited = contributions(data)
    people = [
        u
        for u in await users_get()
        if not search
        or search in (u["username"] or "").lower()
        or search == str(u["user_id"])
    ]
    if sort_by == "added":
        people.sort(key=lambda u: added.get(display_name(u), 0), reverse=True)
    elif sort_by == "edits":
        people.sort(key=lambda u: edited.get(display_name(u), 0), reverse=True)
    elif sort_by == "login":
        people.sort(key=lambda u: u.get("last_login") or datetime.min, reverse=True)
    else:
        people.sort(key=lambda u: (display_name(u) or "").lower())

    rows = "".join(
        f"<tr><td>{ROLE_BADGES[user_role(data, u['user_id'])]} "
        f"<a href='{home}users/{u['user_id']}'>"
        f"{html.escape(display_name(u) or 'ID ' + str(u['user_id']))}</a></td>"
        f"<td>{added.get(display_name(u), 0)}</td>"
        f"<td>{edited.get(display_name(u), 0)}</td>"
        f"<td>{u['last_login'].strftime('%d %b %Y') if u.get('last_login') else 'never'}"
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
        f"<h1>👥 Users ({len(people)})</h1>"
        f"<form class='search' action='{home}users'>"
        f"<input type='hidden' name='sort' value='{html.escape(sort_by)}'>"
        f"<input type='search' name='q' value='{html.escape(search)}' "
        "placeholder='🔍 Search by name or ID'><button type='submit'>Search</button>"
        f"</form><p class='muted'>Sort: {sorts}</p><div class='card'><table>"
        "<tr><th>Name</th><th>Added</th><th>Edits</th><th>Last seen</th></tr>"
        f"{rows}</table></div>",
    )


@admins_only
async def person(request: web.Request) -> web.Response:
    """One user: their role, what they've done and, for the owner, what to change."""
    home = request.app[HOME]
    user_id = int(request.match_info["id"])
    user = await user_get(user_id)
    if user is None:
        raise web.HTTPNotFound()
    data = bot_data()
    role = user_role(data, user_id)
    name = display_name(user) or f"ID {user_id}"
    added, edited = contributions(data)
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
        f"<p class='crumbs'><a href='{home}users'>Users</a></p>"
        f"<h1>{ROLE_BADGES[role]} {html.escape(name)}</h1><div class='card'>"
        f"Role: {ROLE_LABELS[role]}<br>ID: <code>{user_id}</code><br>"
        f"Last seen: {seen}<br>"
        f"Added: {added.get(display_name(user), 0)} · "
        f"Edits: {edited.get(display_name(user), 0)}</div>{changes}",
    )


async def person_change(request: web.Request) -> web.Response:
    """The owner gives or removes access or admin rights, after a yes."""
    owner_only(request)
    home = request.app[HOME]
    user_id, action = int(request.match_info["id"]), request.match_info["action"]
    user = await user_get(user_id)
    if user is None or action not in ROLE_CHANGES:
        raise web.HTTPNotFound()
    name = display_name(user) or str(user_id)
    if request.method == "POST":
        status = await change_role(bot_data(), action, user_id, name)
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
            f"Yes, {label.split(' ', 1)[1].lower()}",
        )
        + f"<a class='button quiet' href='{home}users/{user_id}'>Cancel</a>"
        "</div></div>",
    )


async def requests(request: web.Request) -> web.Response:
    """Everything waiting for the owner: access, admin and delete requests."""
    owner_only(request)
    home = request.app[HOME]
    data = bot_data()
    people = pending_requests(data)
    deletes = list(data.get("pending_delete_requests", {}).values())
    items = [
        "<div class='card'>"
        f"<b>{html.escape(str(name))}</b> wants "
        f"{'admin rights' if kind == 'admin' else 'access'}"
        "<div class='actions'>"
        + form(request, f"{home}requests/{kind}/{uid}/approve", "", "✅ Approve")
        + form(request, f"{home}requests/{kind}/{uid}/deny", "", "❌ Deny")
        + "</div></div>"
        for uid, name, kind in people
    ] + [
        "<div class='card'>"
        f"<b>{html.escape(str(r['name'] or r['user_id']))}</b> wants to delete the "
        f"{KINDS[r['kind']]}: {html.escape(r['label'])}<div class='actions'>"
        + form(request, f"{home}requests/delete/{r['id']}/approve", "", "🗑 Delete")
        + form(request, f"{home}requests/delete/{r['id']}/deny", "", "Keep")
        + "</div></div>"
        for r in deletes
    ]
    return respond(
        request,
        "Requests",
        f"<h1>📥 Requests ({len(items)})</h1>"
        + ("".join(items) or "<div class='card'>Nothing waiting.</div>"),
    )


async def request_decide(request: web.Request) -> web.Response:
    """The owner approves or denies one request."""
    owner_only(request)
    kind, target = request.match_info["kind"], int(request.match_info["id"])
    approve = request.match_info["verdict"] == "approve"
    if kind == "delete":
        status = await decide_delete(bot_data(), target, approve)
    elif kind in ("access", "admin"):
        message, name = await decide_request(bot_data(), kind, approve, target)
        status = message.format(name=name)
    else:
        raise web.HTTPNotFound()
    raise done(request, "requests", status)


async def undo(request: web.Request) -> web.Response:
    """The owner undoes an admin's change from the link in its alert email."""
    owner_only(request)
    ref = request.match_info["ref"]
    if request.method == "POST":
        status = await undo_change(bot_data(), request[ACTOR], ref)
        raise done(request, "", status)
    return respond(
        request,
        "Undo this change?",
        "<h1>Undo this change?</h1><div class='card'><p>This puts back what was "
        "there before the change in the alert email. If it's been changed again "
        "since, nothing is undone.</p>"
        + form(request, f"{request.app[HOME]}undo/{html.escape(ref)}", "", "↩️ Undo")
        + "</div>",
    )


async def broadcast(request: web.Request) -> web.Response:
    """For the owner: send a message to everyone, the admins or one person, after
    a preview, the same way the bot's broadcast does."""
    owner_only(request)
    home = request.app[HOME]
    people = sorted(await users_get(), key=lambda u: (display_name(u) or "").lower())
    choices = {"all": "Everyone", "admins": "Admins only"} | {
        str(u["user_id"]): display_name(u) or f"ID {u['user_id']}" for u in people
    }
    sent = await request.post() if request.method == "POST" else {}
    audience = str(sent.get("audience", "all"))
    message = str(sent.get("message", "")).strip()
    if audience not in choices:
        raise web.HTTPBadRequest(text="Pick who to send it to.")

    if sent.get("confirm") and message:
        success, blocked, names = await send_notification_turbine_tech_assist(
            action="broadcast",
            message=message,
            audience=audience if audience in ("all", "admins") else int(audience),
        )
        shown = ", ".join(names[:20]) + (
            f" and {len(names) - 20} more" if len(names) > 20 else ""
        )
        return respond(
            request,
            "Broadcast sent",
            "<h1>📢 Broadcast sent</h1><div class='card'>"
            f"Sent: <b>{success}</b><br>Blocked the bot: <b>{blocked}</b><br>"
            f"Recipients: {html.escape(shown or 'none')}</div>"
            f"<a class='button quiet' href='{home}'>Home</a>",
        )

    if message:
        return respond(
            request,
            "Check the broadcast",
            f"<h1>📢 Send to {html.escape(choices[audience])}?</h1>"
            f"<div class='card'><b>{html.escape(SETTINGS.name)} Update</b>"
            f"<div class='text'>{html.escape(message)}</div></div><div class='actions'>"
            + form(
                request,
                f"{home}broadcast",
                f"<input type='hidden' name='audience' value='{html.escape(audience)}'>"
                f"<input type='hidden' name='message' value='{html.escape(message)}'>"
                "<input type='hidden' name='confirm' value='1'>",
                "📢 Send",
            )
            + f"<a class='button quiet' href='{home}broadcast'>Change it</a></div>",
        )

    options = "".join(
        f"<option value='{html.escape(key)}'"
        f"{' selected' if key == audience else ''}>{html.escape(label)}</option>"
        for key, label in choices.items()
    )
    return respond(
        request,
        "Broadcast",
        "<h1>📢 Broadcast</h1><div class='card'><p>Send a message to the bot's "
        "users. It arrives in Telegram from the bot, the same as a broadcast sent "
        "from the bot. You'll see it before it goes.</p>"
        + form(
            request,
            f"{home}broadcast",
            f"<label>Send to<select name='audience'>{options}</select></label>"
            + field("Message", "message", "", "textarea", required=True),
            "Preview",
        )
        + "</div>",
    )


async def notify_users(request: web.Request) -> web.Response:
    """For the owner: whether users hear about added, edited and deleted items."""
    owner_only(request)
    home = request.app[HOME]
    if request.method == "POST":
        await flip_notify(str((await request.post()).get("verb", "")))
        raise done(request, "notify-users", "✅ Saved")
    switches = "".join(
        "<div class='actions'>"
        + form(
            request,
            f"{home}notify-users",
            f"<input type='hidden' name='verb' value='{verb}'>",
            f"{'✅' if on else '❌'} {label}",
        )
        + f"<span class='muted'>Users are {'told' if on else 'not told'}</span></div>"
        for verb, label, on in notify_switches()
    )
    return respond(
        request,
        "Notify Users",
        f"<h1>🔔 Notify Users</h1><div class='card'><p>{html.escape(NOTIFY_HELP)}</p>"
        f"{switches}</div>",
    )
