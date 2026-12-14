"""People: signing up, feedback, requests, and the owner managing who can do what."""

from collections import Counter
from typing import Any

import sentry_sdk

from ..db import (
    admin_add,
    admin_remove,
    deletes_count,
    feedback_add,
    feedback_get,
    name_request,
    notes_add,
    request_add,
    request_remove,
    user_add,
    user_approve,
    user_rename,
    user_revoke,
)
from ..helpers import is_owner
from ..mail import email_alert
from ..push import push_note
from ..settings import SETTINGS
from ..store import DATA
from . import actor_name

MAX_FEEDBACK = 1000
REQUESTS = {"access": "Access", "admin": "Admin"}
ROLE_LABELS = {
    "owner": "Owner",
    "admin": "Admin",
    "approved": "User",
    "locked": "No access",
}
ROLE_CHANGES = {
    "access_add": ("Give access", "Give {name} access?"),
    "admin_add": (
        "Make admin",
        "Make {name} an admin? They'll be able to add, edit and delete "
        "codes and parts.",
    ),
    "admin_remove": (
        "Remove admin",
        "Remove {name}'s admin rights? They keep normal access.",
    ),
    "access_remove": (
        "Remove access",
        "Remove {name}'s access? They'll be locked out.",
    ),
}
DECISIONS = {
    ("admin", "approve"): "✅ Approved {name} as an admin.",
    ("admin", "deny"): "❌ Denied admin for {name}.",
    ("access", "approve"): "✅ Gave {name} access.",
    ("access", "deny"): "❌ Denied access for {name}.",
    ("name", "approve"): "✅ Renamed {name}.",
    ("name", "deny"): "❌ Kept the name {name}.",
}


def display_name(user: dict[str, Any]) -> str:
    """A saved user's name."""
    return str(user["name"] or "")


def user_role(user_id: int) -> str:
    """The person's role: owner, admin, approved or locked."""
    if is_owner(user_id):
        return "owner"
    if user_id in DATA.admins:
        return "admin"
    if user_id in DATA.approved:
        return "approved"
    return "locked"


def role_changes(role: str) -> list[str]:
    """What the owner can change about someone with this role."""
    return {
        "locked": ["access_add"],
        "approved": ["admin_add", "access_remove"],
        "admin": ["admin_remove", "access_remove"],
    }.get(role, [])


def contributions() -> dict[Any, list[dict[str, Any]]]:
    """Everything each person added or edited, by their account number: each
    fault code, spare part, Library page or vessel, with its kind, whether they
    added it and their edits to it. The Users pages count these and Your
    contributions lists them."""
    found: dict[Any, list[dict[str, Any]]] = {}
    for kind, items in (
        ("Fault code", DATA.codes.values()),
        ("Spare part", DATA.parts),
        ("Library", DATA.content),
        ("Vessel", DATA.vessels),
    ):
        for item in items:
            edits = item.get("edits") or []
            for person in {item.get("added_by"), *(e.get("by") for e in edits)}:
                if person is not None:
                    found.setdefault(person, []).append(
                        {
                            "kind": kind,
                            "item": item,
                            "added": item.get("added_by") == person,
                            "edits": [e for e in edits if e.get("by") == person],
                        }
                    )
    return found


async def contribution_totals() -> Counter[Any]:
    """How many things each person has added, edited and deleted, all counted
    together: the one total the Users list, each person's page and Profile
    show. Deletes come from their notifications, as the items are gone."""
    return Counter(await deletes_count()) + Counter(
        {
            person: sum(c["added"] + len(c["edits"]) for c in done)
            for person, done in contributions().items()
        }
    )


async def tell_user(user_id: int, text: str, email: bool = False) -> None:
    """Tell someone their own news in their notifications, and by email too when
    it's about getting in (email), as they can't see the website before."""
    try:
        await push_note(await notes_add("account", text, user_id=user_id))
    except Exception as e:
        sentry_sdk.capture_exception(e)
    if email:
        await email_alert(text, user_id=user_id)


def _clear_request(user_id: int) -> None:
    for kind in ("access", "admin"):
        DATA.requests[kind].pop(user_id, None)


async def grant_access(user_id: int, email: bool = False) -> None:
    """Let someone in and welcome them, by email too when the owner let them in
    (email), as they may not be looking at the site."""
    await user_approve(user_id)
    DATA.approved.add(user_id)
    _clear_request(user_id)
    await request_remove(user_id)
    await tell_user(
        user_id,
        f"You're in! You now have access to {SETTINGS.name}.\n\n"
        "• Search fault codes, spare parts, task lists and the library\n"
        "• Browse the library for guides, photos and PDFs\n"
        "• Tap Let us know on any page if something's missing or wrong",
        email=email,
    )


async def grant_admin(user_id: int, name: str) -> None:
    """Make someone an admin and tell them what they can now do."""
    await admin_add(user_id, name)
    DATA.admins[user_id] = name
    _clear_request(user_id)
    await request_remove(user_id)
    await tell_user(
        user_id,
        f"You're now an admin of {SETTINGS.name}.\n\n"
        "You can add and edit fault codes, spare parts and library pages, including "
        "photos and PDFs. Changes go live straight away. Deletes need approving "
        "first.",
    )


async def remove_admin(user_id: int) -> None:
    """Take away someone's admin rights; they keep normal access."""
    removed = await admin_remove(user_id)
    await user_approve(user_id)
    DATA.admins.pop(user_id, None)
    DATA.approved.add(user_id)
    if removed:
        await tell_user(user_id, f"Your {SETTINGS.name} admin access has been removed")


async def remove_access(user_id: int) -> None:
    """Lock someone out, admin rights included."""
    await admin_remove(user_id)
    removed = await user_revoke(user_id)
    DATA.admins.pop(user_id, None)
    DATA.approved.discard(user_id)
    if removed:
        await tell_user(user_id, f"Your {SETTINGS.name} access has been removed")


async def change_role(action: str, user_id: int, name: str) -> str:
    """Make one of the ROLE_CHANGES to someone. Returns what to tell the owner."""
    if action not in role_changes(user_role(user_id)):
        return "ℹ️ Nothing to change."
    if action == "access_add":
        await grant_access(user_id, email=True)
        return "✅ Access given."
    if action == "admin_add":
        await grant_admin(user_id, name)
        return "✅ Now an admin."
    if action == "admin_remove":
        await remove_admin(user_id)
        return "✅ Admin rights removed."
    await remove_access(user_id)
    return "✅ Access removed."


async def rename_user(user_id: int, new: str) -> None:
    """Change someone's name. Everything they've added, edited or deleted
    follows, as it keeps their account number."""
    await user_rename(user_id, new)
    DATA.names[user_id] = new
    if user_id in DATA.admins:
        DATA.admins[user_id] = new


async def decide_request(kind: str, approve: bool, user_id: int) -> tuple[str, str]:
    """Approve or deny an access, admin or name request. Returns the message,
    with a {name} placeholder, and the person's name, so each screen can format
    it. A request that's already been decided (a second tap) changes nothing."""
    name = DATA.names.get(user_id) or DATA.requests[kind].get(user_id)
    if user_id not in DATA.requests[kind]:
        return "ℹ️ That request has already been dealt with.", str(name or "")
    if kind == "name":
        new = DATA.requests["name"].pop(user_id)
        await name_request(user_id, None)
        if approve:
            await rename_user(user_id, new)
        await tell_user(
            user_id,
            f"Your name is now {new}."
            if approve
            else f"Your name change to {new} was declined.",
        )
        return DECISIONS[kind, "approve" if approve else "deny"], str(name or "them")
    if not approve:
        DATA.requests[kind].pop(user_id, None)
        await request_remove(user_id)
        what = "admin request" if kind == "admin" else "access request"
        await tell_user(
            user_id,
            f"Your {SETTINGS.name} {what} was declined.",
            email=kind == "access",
        )
    elif kind == "admin":
        await grant_admin(user_id, name or str(user_id))
    else:
        await grant_access(user_id, email=True)
    return DECISIONS[kind, "approve" if approve else "deny"], str(name or "them")


async def register(user: Any) -> None:
    """Record someone the first time they log in, and tell the owner about
    anyone new on the Admin page and their phones."""
    name = user.username or user.full_name
    owner = int(SETTINGS.owner_id or 0)
    if await user_add(user.id, name) and owner and user.id != owner:
        try:
            await push_note(
                await notes_add(
                    "joined", f"{name} joined", f"users/{user.id}", user_id=owner
                )
            )
        except Exception as e:
            sentry_sdk.capture_exception(e)


async def send_feedback(
    user: Any, text: str, thread_id: int | None = None, title: str = ""
) -> str:
    """Start a feedback conversation with the owner under a title, or add to one
    of the person's own (thread_id), and email the owner. Returns what to tell
    them."""
    text, title = text.strip()[:MAX_FEEDBACK], title.strip()[:100]
    if not text or not (title or thread_id):
        return "⚠️ Nothing was sent. Give it a title and type your message first."
    try:
        if thread_id is not None:
            earlier = await feedback_get(thread_id=thread_id)
            if not any(m["user_id"] == user.id for m in earlier):
                return "⚠️ That conversation wasn't found."
            title = earlier[0]["title"] or ""
        thread = await feedback_add(
            user.id, text, thread_id, title=None if thread_id else title
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return "⚠️ Couldn't send it just now. Please try again later."
    await email_alert(
        f"Feedback from {actor_name(user)}: {title}\n\n{text}",
        f"admin/feedback#t{thread}",
    )
    return "✅ Thanks, we've got it."


async def request_name(user: Any, new: str) -> str:
    """Ask the owner to change your name to a new one; asking again replaces
    the waiting one. Returns what to tell the person."""
    new = " ".join(new.split())[:100]
    if len(new.split()) < 2:
        return "⚠️ Enter your full name: first and last."
    name = DATA.names.get(user.id) or actor_name(user)
    if new == name:
        DATA.requests["name"].pop(user.id, None)
        await name_request(user.id, None)
        return "ℹ️ That's already your name."
    DATA.requests["name"][user.id] = new
    await name_request(user.id, new)
    await email_alert(
        f"Name change from {name}\n\n{name} has asked to be called {new}. "
        "Approve or deny it on the Admin page.",
        "admin?open=people",
    )
    return "✅ Sent for approval."


async def request_role(user: Any, kind: str) -> str:
    """Ask the owner for access or admin rights by email; they decide on the
    Admin page. Returns what to tell the person."""
    title = REQUESTS[kind]
    pending = DATA.requests[kind]
    if user.id in pending:
        return "⏳ Your request is already waiting."

    name = actor_name(user)
    pending[user.id] = name
    try:
        await request_add(user.id, kind, name)
    except Exception as e:
        print(f"❌ [DB] Failed to save {kind} request: {e}")
        sentry_sdk.capture_exception(e)

    await email_alert(
        f"{title} request from {name}\n\n{name} has asked for "
        + ("admin rights" if kind == "admin" else "their access back")
        + ". Approve or deny it on the Admin page.",
        "admin?open=people",
    )
    return "✅ Your request has been sent for approval."
