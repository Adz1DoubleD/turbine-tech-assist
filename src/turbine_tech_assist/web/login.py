"""Website accounts without Telegram: sign up, confirm the email, and choose a new
password when it's forgotten."""

import html
import time
from urllib.parse import urlparse

from aiohttp import web

from ..actions.accounts import (
    EMAIL,
    MIN_PASSWORD,
    hash_password,
    link_ok,
    link_token,
)
from ..db import WEB_IDS, account_add, account_get, account_update
from ..mail import send_email
from ..settings import SETTINGS
from .core import ACTOR, HOME, USER, done, field, respond

SENT: dict[tuple[str, str], float] = {}
EMAILS = {
    "verify": (
        "Confirm your email",
        "Hi {name},\n\nConfirm your email for {site} by opening this link:\n\n{link}\n\n"
        "It works for 48 hours. If you didn't ask for this, ignore this email.",
    ),
    "reset": (
        "Choose a new password",
        "Hi {name},\n\nChoose a new password for {site} here:\n\n{link}\n\n"
        "It works for 1 hour. If you didn't ask for this, ignore this email.",
    ),
}


async def email_link(request: web.Request, purpose: str, account: dict) -> bool:
    if time.time() - SENT.get((purpose, account["email"]), 0) < 120:
        return True
    SENT[(purpose, account["email"])] = time.time()
    stamp = account["email"] if purpose == "verify" else account["password_hash"]
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    link = (
        f"{proto}://{request.host}{request.app[HOME]}"
        f"{'verify' if purpose == 'verify' else 'reset'}?t="
        + link_token(purpose, int(account["user_id"]), stamp)
    )
    subject, text = EMAILS[purpose]
    return await send_email(
        account["email"],
        f"{SETTINGS.name}: {subject}",
        text.format(name=account["name"], site=SETTINGS.name, link=link),
    )


async def posted(request: web.Request) -> dict[str, str]:
    origin = request.headers.get("Origin")
    if origin and urlparse(origin).netloc != request.host:
        raise web.HTTPForbidden(text="This form has expired. Go back and try again.")
    return {k: str(v)[:255] for k, v in (await request.post()).items()}


async def signup(request: web.Request) -> web.Response:
    home = request.app[HOME]
    problem = ""
    sent = await posted(request) if request.method == "POST" else {}
    name = " ".join(sent.get("name", "").split())[:100]
    email = sent.get("email", "").strip().lower()
    if sent:
        password = sent.get("password", "")
        if not name:
            problem = "Enter your name."
        elif not EMAIL.fullmatch(email):
            problem = "Enter a valid email address."
        elif len(password) < MIN_PASSWORD:
            problem = f"Use a password of at least {MIN_PASSWORD} characters."
        elif password != sent.get("password2", ""):
            problem = "The two passwords don't match."
        else:
            account = await account_get(email=email)
            if account is None:
                user_id = await account_add(email, name, hash_password(password))
                account = await account_get(user_id=user_id) if user_id else None
            ok = (
                await email_link(request, "verify", account)
                if account and not account["verified"]
                else True
            )
            return respond(
                request,
                "Check your email",
                "<h1>Check your email</h1><div class='card'>"
                + (
                    f"We've sent a link to <b>{html.escape(email)}</b>. Open it to "
                    "confirm your email, then log in."
                    if ok
                    else "Your account is made, but email isn't set up yet so the "
                    "link couldn't be sent. Ask the owner."
                )
                + f"</div><a class='button quiet' href='{home}login'>Log in</a>",
            )
    return respond(
        request,
        "Create an account",
        "<h1>Create an account</h1>"
        + (f"<div class='card note'>{html.escape(problem)}</div>" if problem else "")
        + f"<div class='card'><form method='post' action='{home}signup'>"
        + field("Your name", "name", name, autocomplete="name", required=True)
        + field("Email", "email", email, "email", autocomplete="email", required=True)
        + field(
            f"Password (at least {MIN_PASSWORD} characters)",
            "password",
            kind="password",
            autocomplete="new-password",
            minlength=MIN_PASSWORD,
            required=True,
        )
        + field(
            "Password again",
            "password2",
            kind="password",
            autocomplete="new-password",
            required=True,
        )
        + "<button type='submit'>Create account</button></form>"
        "<p class='muted'>After confirming your email, ask for access. The owner "
        "approves everyone before they can see the content.</p></div>"
        f"<p>Already have an account? <a href='{home}login'>Log in</a></p>",
    )


async def verify(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if request.method == "POST":
        account = await account_get(email=(await posted(request)).get("email", ""))
        if account and not account["verified"]:
            await email_link(request, "verify", account)
        return respond(
            request,
            "Check your email",
            "<h1>Check your email</h1><div class='card'>If that email still needs "
            "confirming, we've sent a new link.</div>",
        )
    token = request.query.get("t", "")
    user_id = token.split(".")[0]
    account = await account_get(user_id=int(user_id)) if user_id.isdigit() else None
    if account and link_ok("verify", token, account["email"]):
        await account_update(account["user_id"], verified=1)
        return respond(
            request,
            "Email confirmed",
            "<h1>Email confirmed</h1><div class='card'>Thanks. You can log in now."
            f"</div><a class='button' href='{home}login'>Log in</a>",
        )
    return respond(
        request,
        "Link expired",
        "<h1>That link didn't work</h1><div class='card'>It may have expired. Log "
        "in to have a new one sent.</div>"
        f"<a class='button quiet' href='{home}login'>Log in</a>",
        400,
    )


async def forgot(request: web.Request) -> web.Response:
    home = request.app[HOME]
    if request.method == "POST":
        account = await account_get(email=(await posted(request)).get("email", ""))
        if account:
            await email_link(request, "reset", account)
        return respond(
            request,
            "Check your email",
            "<h1>Check your email</h1><div class='card'>If there's an account for "
            "that email, we've sent a link to choose a new password. It works for "
            "1 hour.</div>",
        )
    return respond(
        request,
        "Forgot your password?",
        "<h1>Forgot your password?</h1><div class='card'>"
        f"<form method='post' action='{home}forgot'>"
        + field("Email", "email", kind="email", autocomplete="email", required=True)
        + "<button type='submit'>Send me a link</button></form></div>",
    )


async def reset(request: web.Request) -> web.Response:
    home = request.app[HOME]
    sent = await posted(request) if request.method == "POST" else {}
    token = sent.get("t") or request.query.get("t", "")
    user_id = token.split(".")[0]
    account = await account_get(user_id=int(user_id)) if user_id.isdigit() else None
    if not (account and link_ok("reset", token, account["password_hash"])):
        return respond(
            request,
            "Link expired",
            "<h1>That link didn't work</h1><div class='card'>It may have expired or "
            "been used already.</div>"
            f"<a class='button quiet' href='{home}forgot'>Send a new link</a>",
            400,
        )
    problem = ""
    if sent:
        password = sent.get("password", "")
        if len(password) < MIN_PASSWORD:
            problem = f"Use a password of at least {MIN_PASSWORD} characters."
        elif password != sent.get("password2", ""):
            problem = "The two passwords don't match."
        else:
            await account_update(
                account["user_id"],
                password_hash=hash_password(password),
                verified=1,
                failed_logins=0,
            )
            return respond(
                request,
                "Password changed",
                "<h1>Password changed</h1><div class='card'>You can log in with "
                f"your new password.</div><a class='button' href='{home}login'>"
                "Log in</a>",
            )
    return respond(
        request,
        "Choose a new password",
        "<h1>Choose a new password</h1>"
        + (f"<div class='card note'>{html.escape(problem)}</div>" if problem else "")
        + f"<div class='card'><form method='post' action='{home}reset'>"
        f"<input type='hidden' name='t' value='{html.escape(token)}'>"
        + field(
            f"New password (at least {MIN_PASSWORD} characters)",
            "password",
            kind="password",
            autocomplete="new-password",
            minlength=MIN_PASSWORD,
            required=True,
        )
        + field(
            "New password again",
            "password2",
            kind="password",
            autocomplete="new-password",
            required=True,
        )
        + "<button type='submit'>Save password</button></form></div>",
    )


async def add_email(request: web.Request) -> web.Response:
    if request[USER] >= WEB_IDS or await account_get(user_id=request[USER]):
        raise done(request, "settings", "You already have an email login.")
    sent = await request.post()
    email = str(sent.get("email", "")).strip().lower()[:255]
    password = str(sent.get("password", ""))[:200]
    if not EMAIL.fullmatch(email):
        raise done(request, "settings", "⚠️ Enter a valid email address.")
    if len(password) < MIN_PASSWORD:
        raise done(
            request,
            "settings",
            f"⚠️ Use a password of at least {MIN_PASSWORD} characters.",
        )
    actor = request[ACTOR]
    name = actor.full_name or actor.username or "Telegram user"
    if not await account_add(email, name[:100], hash_password(password), request[USER]):
        raise done(request, "settings", "⚠️ That email is already used.")
    account = await account_get(user_id=request[USER])
    ok = await email_link(request, "verify", account)
    raise done(
        request,
        "settings",
        f"📧 Check {email} for a link to confirm it."
        if ok
        else "⚠️ Saved, but email isn't set up yet so the link couldn't be sent.",
    )
