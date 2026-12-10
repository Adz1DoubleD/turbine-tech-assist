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
        "<h1>Feedback</h1><div class='card'>"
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
    """Appearance, which emails to get, admin requests and logging out."""
    home = request.app[HOME]
    verbs = {"added": "Added", "edited": "Edited", "deleted": "Deleted"}
    if request.method == "POST":
        sent = await request.post()
        do = str(sent.get("do", ""))
        if do == "admin" and not request[ADMIN]:
            status = await request_role(bot_data(), request[ACTOR], "admin")
        elif do in verbs and request[ADMIN]:
            on = await email_mute_toggle(request[USER], do)
            status = f"📧 Emails when something is {do}: {'on' if on else 'off'}"
        elif do in verbs or do == "news":
            on = not await email_mute_toggle(request[USER], do, "email_wanted")
            status = (
                f"📧 New feature emails: {'on' if on else 'off'}"
                if do == "news"
                else f"📧 Emails when something is {do}: {'on' if on else 'off'}"
            )
        else:
            raise web.HTTPBadRequest(text="Unknown setting.")
        raise done(request, "settings", status)

    account = await account_get(user_id=request[USER])
    muted = (await email_muted()).get(request[USER], set()) if request[ADMIN] else set()
    wanted = (await email_muted("email_wanted")).get(request[USER], set())
    choices = {
        verb: (verb not in muted) if request[ADMIN] else (verb in wanted)
        for verb in verbs
    } | {"news": "news" in wanted}
    return respond(
        request,
        "Settings",
        "<h1>Settings</h1><h2>Appearance</h2><div class='card picks'>"
        + "".join(
            f"<button type='button' data-pick='{v}' aria-pressed='false' "
            f"onclick=\"setTheme('{v}')\">{label}</button>"
            for v, label in (
                ("light", "Light"),
                ("dark", "Dark"),
                ("auto", "Auto"),
            )
        )
        + "</div><script>(function(){var v='auto';try{v=localStorage.getItem("
        "'theme')||'auto'}catch(e){}document.querySelectorAll('[data-pick]')"
        ".forEach(function(b){b.setAttribute('aria-pressed',b.dataset.pick===v)})"
        "})()</script>"
        + "".join(
            f"<h2>{heading}</h2><ul class='list'>"
            + "".join(
                "<li><div class='actions' style='padding: 6px 16px; margin: 0'>"
                f"<span style='flex: 1'>{label}</span>"
                f"<span class='muted'>{'On' if choices[verb] else 'Off'}</span>"
                + form(
                    request,
                    f"{home}settings",
                    f"<input type='hidden' name='do' value='{verb}'>",
                    "Turn Off" if choices[verb] else "Turn On",
                )
                + "</div></li>"
                for verb, label in rows
            )
            + "</ul>"
            for heading, rows in (
                ("Email me when something is…", list(verbs.items())),
                ("Email me about", [("news", "New features")]),
            )
        )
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
                "Request Admin",
            )
            + "</div>"
        )
        + "<div class='logout'>"
        + form(request, f"{home}logout", "", "Log out")
        + "</div>",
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
