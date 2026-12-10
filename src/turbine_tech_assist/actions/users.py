"""People: signing up, feedback, requests, and the owner managing who can do what."""

from collections import Counter
from typing import Any

import sentry_sdk

from ..db import (
    admin_add,
    admin_remove,
    request_add,
    request_remove,
    user_add,
    user_approve,
    user_revoke,
)
from ..helpers import is_owner
from ..mail import email_alert
from ..notify import send_notification_turbine_tech_assist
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
}


def display_name(user: dict[str, Any]) -> str:
    """A saved user's name."""
    return str(user["name"] or "")


def pending_requests() -> list[tuple[int, str, str]]:
    """Waiting access and admin requests as (user id, name, "access" or "admin")."""
    return [
        (uid, name, kind)
        for kind in ("access", "admin")
        for uid, name in DATA.requests[kind].items()
    ]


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


def contributions() -> tuple[Counter, Counter]:
    """How many codes and parts each person added, and how many edits they made to
    codes, parts and content."""
    items = [
        *DATA.codes.values(),
        *DATA.parts,
        *DATA.content,
    ]
    added = Counter(i["added_by"] for i in items if i.get("added_by"))
    edited = Counter(e["by"] for i in items for e in (i.get("edits") or []))
    return added, edited


async def tell_user(user_id: int, text: str) -> None:
    """Email someone their own news; nothing happens without an email login."""
    await email_alert(text, user_id=user_id)


def _clear_request(user_id: int) -> None:
    for kind in ("access", "admin"):
        DATA.requests[kind].pop(user_id, None)


async def grant_access(user_id: int) -> None:
    """Let someone in and welcome them."""
    await user_approve(user_id)
    DATA.approved.add(user_id)
    _clear_request(user_id)
    await request_remove(user_id)
    await tell_user(
        user_id,
        f"✅ You're in! You now have access to {SETTINGS.name}.\n\n"
        "• Search fault codes, spare parts and Task Lists\n"
        "• Browse the Library for guides, photos and PDFs\n"
        "• Use Feedback on the home page if something's missing or wrong",
    )


async def grant_admin(user_id: int, name: str) -> None:
    """Make someone an admin and tell them what they can now do."""
    await admin_add(user_id, name)
    DATA.admins[user_id] = name
    _clear_request(user_id)
    await request_remove(user_id)
    await tell_user(
        user_id,
        f"🛡️ You're now an admin of {SETTINGS.name}.\n\n"
        "You can add and edit fault codes, spare parts and Library pages, including "
        "photos and PDFs. Changes go live straight away. Deletes need the "
        "owner's OK first.",
    )


async def remove_admin(user_id: int) -> None:
    """Take away someone's admin rights; they keep normal access."""
    removed = await admin_remove(user_id)
    await user_approve(user_id)
    DATA.admins.pop(user_id, None)
    DATA.approved.add(user_id)
    if removed:
        await send_notification_turbine_tech_assist(
            action="admin_revoked", target_id=user_id
        )


async def remove_access(user_id: int) -> None:
    """Lock someone out, admin rights included."""
    await admin_remove(user_id)
    removed = await user_revoke(user_id)
    DATA.admins.pop(user_id, None)
    DATA.approved.discard(user_id)
    if removed:
        await send_notification_turbine_tech_assist(
            action="access_revoked", target_id=user_id
        )


async def change_role(action: str, user_id: int, name: str) -> str:
    """Make one of the ROLE_CHANGES to someone. Returns what to tell the owner."""
    if action not in role_changes(user_role(user_id)):
        return "ℹ️ Nothing to change."
    if action == "access_add":
        await grant_access(user_id)
        return "✅ Access given."
    if action == "admin_add":
        await grant_admin(user_id, name)
        return "✅ Now an admin."
    if action == "admin_remove":
        await remove_admin(user_id)
        return "✅ Admin rights removed."
    await remove_access(user_id)
    return "✅ Access removed."


async def decide_request(kind: str, approve: bool, user_id: int) -> tuple[str, str]:
    """Approve or deny an access or admin request. Returns the message, with a
    {name} placeholder, and the person's name, so each screen can format it."""
    name = DATA.requests[kind].get(user_id)
    if not approve:
        DATA.requests[kind].pop(user_id, None)
        await request_remove(user_id)
        what = "admin request" if kind == "admin" else "access request"
        await tell_user(user_id, f"❌ Your {SETTINGS.name} {what} was declined.")
    elif kind == "admin":
        await grant_admin(user_id, name or str(user_id))
    else:
        await grant_access(user_id)
    return DECISIONS[kind, "approve" if approve else "deny"], str(name or user_id)


async def register(user: Any) -> None:
    """Record someone the first time they log in, and tell the owner about a new
    user."""
    if await user_add(user.id, user.username or user.full_name):
        await send_notification_turbine_tech_assist(user)


async def send_feedback(user: Any, text: str) -> str:
    """Pass someone's feedback to the admins. Returns what to tell them."""
    text = text.strip()
    if not text:
        return "⚠️ Nothing was sent. Type your message first."
    try:
        await send_notification_turbine_tech_assist(
            user, "feedback", message=text[:MAX_FEEDBACK]
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return "⚠️ Couldn't send it just now. Please try again later."
    return "✅ Thanks, sent to the admins."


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
        f"{title.lower()} to {SETTINGS.name}. Approve or deny it on the Admin page.",
        path="admin",
        owner_only=True,
    )
    return "✅ Your request has been sent to the owner."
