"""Logging in with Telegram, the session cookie and the checks on every request."""

import base64
import hashlib
import hmac
import html
import json
import time
from collections.abc import Awaitable, Callable
from types import SimpleNamespace

import sentry_sdk
from aiohttp import web

import turbine_tech_assist

from ..actions.users import register
from ..helpers import is_owner
from ..settings import SETTINGS
from .core import (
    ACTOR,
    ADMIN,
    BOT,
    HOME,
    LOGIN_MAX_AGE,
    OPEN_PATHS,
    OWNER,
    SESSION_COOKIE,
    SESSION_DAYS,
    TOKEN,
    USER,
    bot_data,
    form,
    respond,
    signature,
)


@web.middleware
async def signed_in(
    request: web.Request,
    handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
) -> web.StreamResponse:
    """Let through only approved people with a valid session, and only forms that
    carry their token."""
    try:
        if request.match_info.route.resource is None or any(
            request.path == request.app[HOME].rstrip("/") + p for p in OPEN_PATHS
        ):
            return await handler(request)

        session = (request.cookies.get(SESSION_COOKIE) or "").split(".")
        if not (
            len(session) == 4
            and session[0].isdigit()
            and session[1].isdigit()
            and int(session[1]) > time.time()
            and hmac.compare_digest(signature(".".join(session[:3])), session[3])
        ):
            return await login(request)

        uid = int(session[0])
        username, full_name = json.loads(base64.urlsafe_b64decode(session[2]))
        data = bot_data()
        bot = turbine_tech_assist.application
        request[USER] = uid
        request[ACTOR] = SimpleNamespace(id=uid, username=username, full_name=full_name)
        request[OWNER] = is_owner(uid)
        request[ADMIN] = request[OWNER] or uid in data.get(
            "turbine_tech_assist_admins", {}
        )
        request[BOT] = bot.bot.username if bot is not None else ""
        request[TOKEN] = signature(f"form:{uid}:{session[1]}")

        if request.method == "POST":
            sent = (await request.post()).get("csrf", "")
            if not (
                isinstance(sent, str) and hmac.compare_digest(sent, request[TOKEN])
            ):
                raise web.HTTPForbidden(
                    text="This form has expired. Go back and try again."
                )

        if not (
            request[ADMIN] or uid in data.get("turbine_tech_assist_approved", set())
        ):
            asking = request.app[HOME] + "request-access"
            if request.method == "POST" and request.path == asking:
                return await handler(request)
            return respond(
                request,
                "Not approved yet",
                "<h1>Not approved yet</h1><div class='card'>"
                "<p>You're logged in, but you haven't been given access yet. Ask the "
                "owner for it, then come back here once you're approved.</p>"
                + form(request, asking, "", "🙋 Request Access")
                + "</div>",
                403,
            )

        return await handler(request)
    except web.HTTPException:
        raise
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return respond(
            request,
            "Something went wrong",
            "<h1>Something went wrong</h1><div class='card'>It's been logged. "
            "Please try again.</div>",
            500,
        )


async def headers(request: web.Request, response: web.StreamResponse) -> None:
    """Security headers on every response; pages aren't cached."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers.setdefault("Cache-Control", "private, no-store")


async def login(request: web.Request) -> web.Response:
    """The Telegram login button, and the page Telegram sends people back to."""
    home = request.app[HOME]
    params = dict(request.query)
    given = params.pop("hash", "")
    if given:
        check = "\n".join(f"{k}={params[k]}" for k in sorted(params))
        expected = hmac.new(
            hashlib.sha256((SETTINGS.token or "").encode()).digest(),
            check.encode(),
            hashlib.sha256,
        ).hexdigest()
        auth_date = params.get("auth_date", "")
        if (
            hmac.compare_digest(expected, given)
            and params.get("id", "").isdigit()
            and auth_date.isdigit()
            and time.time() - int(auth_date) < LOGIN_MAX_AGE
        ):
            user = SimpleNamespace(
                id=int(params["id"]),
                username=params.get("username") or None,
                full_name=" ".join(
                    filter(None, (params.get("first_name"), params.get("last_name")))
                ),
            )
            await register(user)
            name = base64.urlsafe_b64encode(
                json.dumps([user.username, user.full_name]).encode()
            ).decode()
            value = f"{user.id}.{int(time.time()) + SESSION_DAYS * 86400}.{name}"
            response = web.HTTPFound(home)
            response.set_cookie(
                SESSION_COOKIE,
                f"{value}.{signature(value)}",
                max_age=SESSION_DAYS * 86400,
                path=home,
                httponly=True,
                secure=request.headers.get("X-Forwarded-Proto", request.scheme)
                == "https",
                samesite="Lax",
            )
            raise response

    bot = turbine_tech_assist.application
    name = bot.bot.username if bot is not None else ""
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    auth_url = f"{proto}://{request.host}{home}login"
    failed = (
        "<p class='muted'>That login didn't work or has expired. Please try again.</p>"
        if given
        else ""
    )
    return respond(
        request,
        f"{SETTINGS.name} login",
        f"<h1>Log in</h1><div class='card'><p>Log in with your Telegram account. "
        "You'll see the same things you can see in the bot.</p>"
        f"{failed}"
        "<script async src='https://telegram.org/js/telegram-widget.js?22' "
        f"data-telegram-login='{html.escape(name)}' data-size='large' "
        f"data-auth-url='{html.escape(auth_url)}'></script></div>",
    )


async def logout(request: web.Request) -> web.Response:
    """Forget the session."""
    response = web.HTTPFound(request.app[HOME])
    response.del_cookie(SESSION_COOKIE, path=request.app[HOME])
    raise response
