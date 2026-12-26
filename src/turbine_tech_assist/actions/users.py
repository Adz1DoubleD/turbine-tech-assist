"""People: signing up, feedback, requests, and the owner managing who can do what."""

import logging
from collections import Counter
from typing import Any

import sentry_sdk

from ..db import (
    admin_add,
    admin_remove,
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
from ..push import push_note, push_to
from ..settings import SETTINGS
from ..store import DATA
from . import actor_name

MAX_FEEDBACK = 1000
ROLE_LABELS = {
    "owner": "Owner",
    "admin": "Admin",
    "approved": "User",
    "locked": "No access",
}
ROLE_CHANGES = {
    "access_add": ("Give Access", "Give {name} access?"),
    "admin_add": (
        "Make Admin",
        "Make {name} an admin? They'll be able to add, edit and remove anything "
        "straight away, and approve what users send in.",
    ),
    "admin_remove": (
        "Remove Admin",
        "Remove {name}'s admin rights? They keep normal access.",
    ),
    "access_remove": (
        "Remove Access",
        "Remove {name}'s access? They'll be locked out.",
    ),
}
DECISIONS = {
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
    """Everything live each person added or edited, by their account number:
    each fault code, spare part, task list or Library item, with its kind,
    whether they added it (a folder's adding doesn't count) and their edits to
    it (undos don't count). People counts these and lists them."""
    found: dict[Any, list[dict[str, Any]]] = {}
    for kind, items in (
        ("Fault code", DATA.codes.values()),
        ("Spare part", DATA.parts),
        ("Task list", DATA.task_list_info.values()),
        ("Library", DATA.content),
    ):
        for item in items:
            edits = [e for e in item.get("edits") or [] if not e.get("undo")]
            for person in {item.get("added_by"), *(e.get("by") for e in edits)}:
                if person is not None:
                    found.setdefault(person, []).append(
                        {
                            "kind": kind,
                            "item": item,
                            "added": item.get("added_by") == person
                            and item.get("type") != "folder",
                            "edits": [e for e in edits if e.get("by") == person],
                        }
                    )
    return found


def contribution_totals() -> dict[str, Counter[Any]]:
    """How many things each person has added and edited: the counts People
    shows."""
    done = contributions()
    return {
        "added": Counter({p: sum(c["added"] for c in d) for p, d in done.items()}),
        "edited": Counter(
            {p: sum(len(c["edits"]) for c in d) for p, d in done.items()}
        ),
    }


async def tell_user(
    user_id: int, text: str, email: bool = False, path: str = ""
) -> None:
    """Tell someone their own news in their notifications, and by email too
    (email) when it matters outside the website, with a button to path."""
    try:
        await push_note(await notes_add("account", text, path, user_id=user_id))
    except Exception as e:
        sentry_sdk.capture_exception(e)
    if email:
        await email_alert(text, path, user_id=user_id)


def _clear_request(user_id: int) -> None:
    DATA.requests["access"].pop(user_id, None)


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
        "• Add or fix anything that's missing or wrong: an admin approves it",
        email=email,
    )


async def grant_admin(user_id: int, name: str) -> None:
    """Make someone an admin and tell them, by email too, what they can now do."""
    await admin_add(user_id, name)
    DATA.admins[user_id] = name
    _clear_request(user_id)
    await request_remove(user_id)
    await tell_user(
        user_id,
        f"You're now an admin of {SETTINGS.name}\n\n"
        "• Add, edit and remove fault codes, spare parts, task lists and library "
        "pages, with photos and PDFs. Your changes go live straight away.\n"
        "• Approve or decline what users send in, from the Admin page.\n"
        "• Undo any edit from an entry's history.",
        email=True,
        path="admin",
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
    """Approve or deny an access or name request. Returns the message,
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
        await tell_user(
            user_id, f"Your {SETTINGS.name} access request was declined.", email=True
        )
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
    if SETTINGS.owner_id:
        await push_to(
            None,
            [int(SETTINGS.owner_id)],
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
    if SETTINGS.owner_id:
        await push_to(
            None,
            [int(SETTINGS.owner_id)],
            f"Name change from {name}\n\n{name} has asked to be called {new}. "
            "Approve or deny it on the Admin page.",
            "admin?open=people",
        )
    return "⏳ Sent for approval."


async def request_access(user: Any) -> str:
    """Ask the owner for access back; they decide on the Admin page. Returns
    what to tell the person."""
    pending = DATA.requests["access"]
    if user.id in pending:
        return "⏳ Your request is already waiting."

    name = actor_name(user)
    pending[user.id] = name
    try:
        await request_add(user.id, "access", name)
    except Exception:
        logging.exception("Turbine Tech Assist failed to save an access request")

    if SETTINGS.owner_id:
        await push_to(
            None,
            [int(SETTINGS.owner_id)],
            f"Access request from {name}\n\n{name} has asked for their access back. "
            "Approve or deny it on the Admin page.",
            "admin?open=people",
        )
    return "⏳ Your request has been sent for approval."
