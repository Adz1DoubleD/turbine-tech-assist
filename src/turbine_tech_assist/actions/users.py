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
from ..helpers import escape_markdown, is_owner
from ..mail import email_alert
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from . import actor_name

MAX_FEEDBACK = 1000
REQUESTS = {
    "access": ("🔑", "Access", "pending_access_requests"),
    "admin": ("🙋", "Admin", "pending_admin_requests"),
}
ROLE_BADGES = {"owner": "👑", "admin": "🛡️", "approved": "✅", "locked": "🔒"}
ROLE_LABELS = {
    "owner": "Owner",
    "admin": "Admin",
    "approved": "Approved user",
    "locked": "No access",
}
ROLE_CHANGES = {
    "access_add": ("✅ Give access", "Give {name} access?"),
    "admin_add": (
        "🛡️ Make admin",
        "Make {name} an admin? They'll be able to add, edit and delete "
        "codes and parts.",
    ),
    "admin_remove": (
        "⬇️ Remove admin",
        "Remove {name}'s admin rights? They keep normal access.",
    ),
    "access_remove": (
        "🚫 Remove access",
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
    """A saved user's name: @username for a one-word username, else the name."""
    name = user["username"]
    if name and " " not in name:
        name = f"@{name}"
    return name


def pending_requests(bot_data: dict) -> list[tuple[int, str, str]]:
    """Waiting access and admin requests as (user id, name, "access" or "admin")."""
    return [
        (uid, name, kind)
        for kind in ("access", "admin")
        for uid, name in bot_data.get(f"pending_{kind}_requests", {}).items()
    ]


def user_role(bot_data: dict, user_id: int) -> str:
    """The person's role: owner, admin, approved or locked."""
    if is_owner(user_id):
        return "owner"
    if user_id in bot_data.get("turbine_tech_assist_admins", {}):
        return "admin"
    if user_id in bot_data.get("turbine_tech_assist_approved", set()):
        return "approved"
    return "locked"


def role_changes(role: str) -> list[str]:
    """What the owner can change about someone with this role."""
    return {
        "locked": ["access_add"],
        "approved": ["admin_add", "access_remove"],
        "admin": ["admin_remove", "access_remove"],
    }.get(role, [])


def contributions(bot_data: dict) -> tuple[Counter, Counter]:
    """How many codes and parts each person added, and how many edits they made."""
    items = [*bot_data.get("codes", {}).values(), *bot_data.get("parts", [])]
    added = Counter(i["added_by"] for i in items if i.get("added_by"))
    edited = Counter(e["by"] for i in items for e in (i.get("edits") or []))
    return added, edited


async def tell_user(user_id: int, text: str) -> None:
    """Email someone their own news; nothing happens without an email login."""
    await email_alert(text, user_id=user_id)


def _clear_request(bot_data: dict, user_id: int) -> None:
    for kind in ("access", "admin"):
        bot_data.get(f"pending_{kind}_requests", {}).pop(user_id, None)


async def grant_access(bot_data: dict, user_id: int) -> None:
    """Let someone in and welcome them."""
    await user_approve(user_id)
    bot_data.setdefault("turbine_tech_assist_approved", set()).add(user_id)
    _clear_request(bot_data, user_id)
    await request_remove(user_id)
    await tell_user(
        user_id,
        f"✅ *You're in!* You now have access to {escape_markdown(SETTINGS.name)}.\n\n"
        "• Search fault codes, spare parts and Task Lists\n"
        "• Browse the content for guides, photos and PDFs\n"
        "• Use 💬 Feedback if something's missing or wrong",
    )


async def grant_admin(bot_data: dict, user_id: int, name: str) -> None:
    """Make someone an admin and tell them what they can now do."""
    await admin_add(user_id, name.lstrip("@"))
    bot_data.setdefault("turbine_tech_assist_admins", {})[user_id] = name
    _clear_request(bot_data, user_id)
    await request_remove(user_id)
    await tell_user(
        user_id,
        f"🛡️ *You're now an admin* of {escape_markdown(SETTINGS.name)}.\n\n"
        "You can add and edit fault codes, spare parts and content pages, including "
        "photos and PDFs. Changes go live straight away. Deletes need the "
        "owner's OK first.",
    )


async def remove_admin(bot_data: dict, user_id: int) -> None:
    """Take away someone's admin rights; they keep normal access."""
    removed = await admin_remove(user_id)
    await user_approve(user_id)
    bot_data.get("turbine_tech_assist_admins", {}).pop(user_id, None)
    bot_data.setdefault("turbine_tech_assist_approved", set()).add(user_id)
    if removed:
        await send_notification_turbine_tech_assist(
            action="admin_revoked", target_id=user_id
        )


async def remove_access(bot_data: dict, user_id: int) -> None:
    """Lock someone out, admin rights included."""
    await admin_remove(user_id)
    removed = await user_revoke(user_id)
    bot_data.get("turbine_tech_assist_admins", {}).pop(user_id, None)
    bot_data.get("turbine_tech_assist_approved", set()).discard(user_id)
    if removed:
        await send_notification_turbine_tech_assist(
            action="access_revoked", target_id=user_id
        )


async def change_role(bot_data: dict, action: str, user_id: int, name: str) -> str:
    """Make one of the ROLE_CHANGES to someone. Returns what to tell the owner."""
    if action not in role_changes(user_role(bot_data, user_id)):
        return "ℹ️ Nothing to change."
    if action == "access_add":
        await grant_access(bot_data, user_id)
        return "✅ Access given."
    if action == "admin_add":
        await grant_admin(bot_data, user_id, name)
        return "✅ Now an admin."
    if action == "admin_remove":
        await remove_admin(bot_data, user_id)
        return "✅ Admin rights removed."
    await remove_access(bot_data, user_id)
    return "✅ Access removed."


async def decide_request(
    bot_data: dict, kind: str, approve: bool, user_id: int
) -> tuple[str, str]:
    """Approve or deny an access or admin request. Returns the message, with a
    {name} placeholder, and the person's name, so each screen can format it."""
    name = bot_data.get(f"pending_{kind}_requests", {}).get(user_id)
    if not approve:
        bot_data.get(f"pending_{kind}_requests", {}).pop(user_id, None)
        await request_remove(user_id)
        what = "admin request" if kind == "admin" else "access request"
        await tell_user(user_id, f"❌ Your {SETTINGS.name} {what} was declined.")
    elif kind == "admin":
        await grant_admin(bot_data, user_id, name or str(user_id))
    else:
        await grant_access(bot_data, user_id)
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


async def request_role(bot_data: dict, user: Any, kind: str) -> str:
    """Ask the owner for access or admin rights by email; they decide on the
    Requests page. Returns what to tell the person."""
    icon, title, pending_key = REQUESTS[kind]
    pending = bot_data.setdefault(pending_key, {})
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
        f"{icon} *Turbine Tech Assist {title} Request*\n\nFrom: {name}",
        path="requests",
        owner_only=True,
    )
    return "✅ Your request has been sent to the owner."
