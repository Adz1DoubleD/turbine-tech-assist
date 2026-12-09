"""Pages for everyone: sending feedback and their own settings."""

import html

from aiohttp import web

from ..actions.users import MAX_FEEDBACK, request_role, send_feedback
from ..db import account_get, email_mute_toggle, email_muted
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
    """Choose which change emails to get (admins), and ask for admin rights."""
    home = request.app[HOME]
    verbs = {"added": "✅ Added", "edited": "✏️ Edited", "deleted": "🗑️ Deleted"}
    if request.method == "POST":
        sent = await request.post()
        do = str(sent.get("do", ""))
        if do == "admin" and not request[ADMIN]:
            status = await request_role(bot_data(), request[ACTOR], "admin")
        elif do in verbs and request[ADMIN]:
            on = await email_mute_toggle(request[USER], do)
            status = f"📧 Emails when something is {do}: {'on' if on else 'off'}"
        else:
            raise web.HTTPBadRequest(text="Unknown setting.")
        raise done(request, "settings", status)

    account = await account_get(user_id=request[USER])
    muted = (await email_muted()).get(request[USER], set()) if request[ADMIN] else set()
    return respond(
        request,
        "Settings",
        "<h1>👤 Settings</h1>"
        + (
            "<h2>📧 Email me when something is…</h2><ul class='list'>"
            + "".join(
                "<li><div class='actions' style='padding: 6px 16px; margin: 0'>"
                f"<span style='flex: 1'>{label}</span>"
                f"<span class='muted'>{'Off' if verb in muted else 'On'}</span>"
                + form(
                    request,
                    f"{home}settings",
                    f"<input type='hidden' name='do' value='{verb}'>",
                    "Turn On" if verb in muted else "Turn Off",
                )
                + "</div></li>"
                for verb, label in verbs.items()
            )
            + "</ul><p class='muted'>Codes, parts, Task Lists, content and files. "
            "Requests always come through.</p>"
            if request[ADMIN]
            else ""
        )
        + "<h2>📱 Add to your home screen</h2><div class='card'>"
        "<p><b>iPhone:</b> in Safari, tap Share, then <b>Add to Home Screen</b>.</p>"
        "<p><b>Android:</b> in Chrome, tap ⋮, then <b>Add to Home screen</b> or "
        "<b>Install app</b>.</p><p class='muted'>It opens full-screen with its own "
        "icon, like an app.</p></div>"
        + (
            "<div class='card'><p><b>Email login:</b> "
            f"{html.escape(account['email'])}"
            + ("" if account["verified"] else " (not confirmed yet)")
            + f"</p><a href='{home}forgot'>Change your password</a></div>"
            if account
            else ""
        )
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
