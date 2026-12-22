"""The Admin page, People (everyone, with what they've added and edited), each
person, and the owner's access and name requests."""

import html
from collections import Counter
from datetime import datetime
from urllib.parse import quote

from aiohttp import web

from . import devices
from .account import notice_card, notices
from .actions import approvals
from .actions.undo import undo_change
from .actions.users import (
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
from .approving import queue_cards
from .core import (
    ACTOR,
    ADMIN,
    HOME,
    OWNER,
    USER,
    ask_button,
    done,
    field,
    form,
    respond,
)
from .db import (
    account_emails,
    feedback_get,
    notes_get,
    user_get,
    users_get,
)
from .manage import admins_only
from .store import DATA

SORTS = {
    "contributions": "Contributions",
    "name": "Name",
    "role": "Role",
    "invites": "Invites",
    "login": "Last seen",
}


def owner_only(request: web.Request) -> None:
    """Turn away anyone but the owner."""
    if not request[OWNER]:
        raise web.HTTPForbidden(text="You can't do that.")


@admins_only
async def admin(request: web.Request) -> web.Response:
    """Everything for admins: submissions waiting for approval first. The owner
    also answers access and name requests and new feedback here."""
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
        for kind in ("access", "name")
        for uid, asked in (DATA.requests[kind].items() if owner else [])
        for name, wants in [
            (
                DATA.names.get(uid) or asked,
                f"wants to be called <b>{html.escape(asked)}</b>",
            )
            if kind == "name"
            else (asked, "wants their access back")
        ]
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
        (await notices(request, "admin", {"people": people_rows}))[0] if owner else []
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
            "Settings",
            [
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
            "Feedback",
            [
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
        + queue_cards(request)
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


def when(moment: datetime | None) -> str:
    """A date in a list: "12 Mar", with the year when it isn't this year."""
    if not moment:
        return "never"
    return moment.strftime(
        "%d %b" if moment.year == datetime.now().year else "%d %b %Y"
    )


async def users(request: web.Request) -> web.Response:
    """People: everyone with access, with how much they've added and edited
    and how many they've invited, most contributions first. Admins also see
    emails and when people were last seen; the owner also sees no-access
    accounts."""
    home = request.app[HOME]
    admin, owner = request[ADMIN], request[OWNER]
    search = request.query.get("q", "").strip().lower()
    sorts = {k: v for k, v in SORTS.items() if k != "login" or admin}
    sort_by = request.query.get("sort", "contributions")
    sort_by = sort_by if sort_by in sorts else "contributions"
    everyone = [
        u for u in await users_get() if owner or user_role(u["user_id"]) != "locked"
    ]
    totals = contribution_totals()
    columns = {
        "added": ("Added", totals["added"]),
        "edited": ("Edited", totals["edited"]),
        "invites": (
            "Invites",
            Counter(u["invited_by"] for u in everyone if u.get("invited_by")),
        ),
    }
    emails = await account_emails() if admin else {}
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
    done_by = Counter(
        {
            u["user_id"]: totals["added"][u["user_id"]] + totals["edited"][u["user_id"]]
            for u in people
        }
    )
    if sort_by == "contributions":
        people.sort(key=lambda u: (-done_by[u["user_id"]], (u["name"] or "").lower()))
    elif sort_by == "invites":
        people.sort(key=lambda u: -columns["invites"][1].get(u["user_id"], 0))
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
        (
            f"<li><a href='{home}users/{u['user_id']}'>"
            if admin
            else "<li><span class='gone'>"
        )
        + "<span class='grow'>"
        f"{html.escape(display_name(u) or emails.get(u['user_id']) or 'No name')}"
        + (
            "<span class='sub'>"
            + " · ".join(
                html.escape(part)
                for part in (
                    ROLE_LABELS[role] if role != "approved" else "",
                    emails.get(u["user_id"], ""),
                )
                if part
            )
            + "</span>"
            if role != "approved" or u["user_id"] in emails
            else ""
        )
        + "<span class='sub'>"
        + " · ".join(
            f"{label} {c.get(u['user_id'], 0)}" for label, c in columns.values()
        )
        + "</span>"
        + (
            f"<span class='sub'>Joined {when(u.get('created_at'))} · "
            f"Last seen {when(u.get('last_login'))}</span></span></a></li>"
            if admin
            else "</span></span></li>"
        )
        for u in people
        for role in [user_role(u["user_id"])]
    )
    links = " · ".join(
        f"<b>{label}</b>"
        if key == sort_by
        else f"<a href='{home}users?sort={key}&q={quote(search)}'>{label}</a>"
        for key, label in sorts.items()
    )
    return respond(
        request,
        "People",
        f"<div class='heading'><h1>People ({len(people)})</h1>"
        f"<a class='button small' href='{home}invite'>Invite Someone</a></div>"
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
        + (
            "placeholder='Search by name or email'"
            if admin
            else "placeholder='Search by name'"
        )
        + "><button type='submit'>Search</button>"
        f"</form><p class='muted'>Sort: {links}</p><ul class='list'>{rows}</ul>",
        back=("", "Home"),
    )


async def person(request: web.Request) -> web.Response:
    """One person: their role and what they've added and edited. Admins also
    see their email and when they were last seen; the owner what to change."""
    home = request.app[HOME]
    user_id = int(request.match_info["id"])
    user = await user_get(user_id)
    role = user_role(user_id) if user else "locked"
    if user is None or (role == "locked" and not request[OWNER]):
        raise web.HTTPNotFound()
    admin = request[ADMIN]
    email = (await account_emails()).get(user_id) if admin else None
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
    owner = request[OWNER]
    invited_by = user.get("invited_by")
    invites = sum(
        u.get("invited_by") == user_id
        and (owner or user_role(u["user_id"]) != "locked")
        for u in await users_get()
    )
    totals = contribution_totals()
    work = f"users/{user_id}/contributions"
    return respond(
        request,
        name,
        f"<h1>{html.escape(name)}</h1><ul class='list'>"
        + "".join(
            (f"<li><a href='{home}{link}'>" if link else "<li><span class='gone'>")
            + f"<span class='grow'>{label}</span>"
            f"<span class='muted'>{html.escape(value)}</span>"
            + ("</a></li>" if link else "</span></li>")
            for label, value, link, shown in (
                ("Role", ROLE_LABELS[role], "", role != "approved" or admin),
                ("Joined", when(user.get("created_at")), "", True),
                ("Added", str(totals["added"][user_id]), work, True),
                ("Edited", str(totals["edited"][user_id]), work, True),
                ("Email", email or "No website login", "", admin),
                ("Last seen", when(user.get("last_login")), "", admin),
                (
                    "Invited by",
                    DATA.names.get(invited_by or 0) or str(invited_by),
                    f"users/{invited_by}",
                    owner and bool(invited_by),
                ),
                (
                    "Invites",
                    str(invites),
                    f"users?invited_by={user_id}" if invites else "",
                    True,
                ),
                (
                    "Waiting for Approval",
                    str(len(approvals.mine(user_id)) or ""),
                    "waiting",
                    user_id == request[USER] and not admin,
                ),
            )
            if shown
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
        back=("users", "People"),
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
    """The owner approves or denies one access or name request."""
    owner_only(request)
    kind, target = request.match_info["kind"], int(request.match_info["id"])
    if kind not in DATA.requests:
        raise web.HTTPNotFound()
    message, name = await decide_request(
        kind, request.match_info["verdict"] == "approve", target
    )
    raise done(request, "admin", message.format(name=name))


async def undo(request: web.Request) -> web.Response:
    """An admin undoes one edit from an entry's history, then goes back to the
    entry (next)."""
    if not request[ADMIN]:
        raise web.HTTPForbidden(text="Only admins can do that.")
    status = await undo_change(request[ACTOR], request.match_info["ref"])
    back = str((await request.post()).get("next", ""))
    raise done(
        request, back if back and "//" not in back and ":" not in back else "", status
    )
