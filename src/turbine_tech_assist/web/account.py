"""Pages for everyone: sending feedback and their own settings."""

import html

from aiohttp import web

from ..actions.users import MAX_FEEDBACK, request_role, send_feedback
from ..db import account_get, email_choices, email_choices_save
from ..mail import STAFF_EMAILS
from .core import ACTOR, ADMIN, HOME, USER, done, field, form, respond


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
        back=("", "Home"),
    )


async def settings(request: web.Request) -> web.Response:
    """Appearance, which emails to get, admin requests and logging out."""
    home = request.app[HOME]
    verbs = {"added": "Added", "edited": "Edited", "deleted": "Deleted"}
    current = (await email_choices()).get(
        request[USER], set(STAFF_EMAILS) if request[ADMIN] else set()
    )
    if request.method == "POST":
        sent = await request.post()
        do = str(sent.get("do", ""))
        if do == "admin" and not request[ADMIN]:
            status = await request_role(request[ACTOR], "admin")
        elif do in verbs or do == "news":
            current ^= {do}
            await email_choices_save(request[USER], current)
            status = (
                f"ℹ️ New feature emails: {'on' if do in current else 'off'}"
                if do == "news"
                else f"ℹ️ Emails when something is {do}: "
                f"{'on' if do in current else 'off'}"
            )
        else:
            raise web.HTTPBadRequest(text="Unknown setting.")
        raise done(request, "settings", status)

    account = await account_get(user_id=request[USER])
    choices = {verb: verb in current for verb in [*verbs, "news"]}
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
            "<div class='card'><p><b>Name:</b> "
            f"{html.escape(account['name'] or '')}<br>"
            "<span class='muted'>Only the owner can change names.</span></p>"
            "<p><b>Email login:</b> "
            f"{html.escape(account['email'])}"
            + ("" if account["verified"] else " (not confirmed yet)")
            + f"</p><a href='{home}forgot'>Change your password</a></div>"
            if account
            else ""
        )
        + (
            ""
            if request[ADMIN]
            else "<div class='card'><p>Want to add and edit codes, parts and the Library? "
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
    status = await request_role(request[ACTOR], "access")
    return respond(
        request,
        "Access requested",
        f"<h1>Access requested</h1><div class='card'>{html.escape(status)}"
        " You'll be able to use the website once you're approved.</div>",
    )
