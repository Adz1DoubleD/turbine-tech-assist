"""Pages for everyone: sending feedback and their own settings."""

import html

from aiohttp import web

from ..actions.users import MAX_FEEDBACK, request_role, send_feedback
from ..db import account_get, user_notifications_get, user_notifications_toggle
from .core import ACTOR, ADMIN, HOME, USER, bot_data, done, field, form, respond


async def feedback(request: web.Request) -> web.Response:
    """Send the admins a message."""
    home = request.app[HOME]
    if request.method == "POST":
        sent = await request.post()
        status = await send_feedback(request[ACTOR], str(sent.get("message", "")))
        raise done(request, "" if status.startswith("✅") else "feedback", status)
    return respond(
        request,
        "Feedback",
        "<h1>💬 Feedback</h1><div class='card'>"
        "<p>What would you like to tell the admins? For example: advice that's out "
        "of date, or a manual that's missing.</p>"
        + form(
            request,
            f"{home}feedback",
            field(
                "Message",
                "message",
                "",
                "textarea",
                maxlength=MAX_FEEDBACK,
                required=True,
            ),
            "Send",
        )
        + "</div>",
    )


async def settings(request: web.Request) -> web.Response:
    """Turn update notifications on or off, and ask for admin rights."""
    home = request.app[HOME]
    if request.method == "POST":
        sent = await request.post()
        if sent.get("do") == "admin" and not request[ADMIN]:
            status = await request_role(bot_data(), request[ACTOR], "admin")
        else:
            enabled = await user_notifications_toggle(request[USER])
            status = "🔔 Notifications on" if enabled else "🔕 Notifications off"
        raise done(request, "settings", status)

    enabled = await user_notifications_get(request[USER])
    account = await account_get(user_id=request[USER])
    email_login = (
        "<div class='card'><p><b>Email login:</b> "
        f"{html.escape(account['email'])}"
        + ("" if account["verified"] else " (not confirmed yet)")
        + f"</p><a href='{home}forgot'>Change your password</a></div>"
        if account
        else ""
    )
    return respond(
        request,
        "Settings",
        "<h1>👤 Settings</h1><div class='card'>"
        f"<p><b>Code update notifications:</b> {'🔔 On' if enabled else '🔕 Off'}<br>"
        "<span class='muted'>Announcements from the admin always come through.</span>"
        "</p>"
        + form(
            request,
            f"{home}settings",
            "<input type='hidden' name='do' value='notifications'>",
            "🔕 Turn Off" if enabled else "🔔 Turn On",
        )
        + "</div>"
        + email_login
        + (
            ""
            if request[ADMIN]
            else "<div class='card'><p>Want to add and edit codes, parts and content? "
            "Ask for admin rights.</p>"
            + form(
                request,
                f"{home}settings",
                "<input type='hidden' name='do' value='admin'>",
                "🙋 Request Admin",
            )
            + "</div>"
        ),
    )


async def request_access(request: web.Request) -> web.Response:
    """For someone logged in but not approved: ask the owner for access."""
    status = await request_role(bot_data(), request[ACTOR], "access")
    return respond(
        request,
        "Access requested",
        f"<h1>Access requested</h1><div class='card'>{html.escape(status)}"
        " You'll be able to use the website once you're approved.</div>",
    )
