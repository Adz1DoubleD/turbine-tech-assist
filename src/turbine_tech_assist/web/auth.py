"""Logging in with an email and password, the session cookie and the checks on
every request."""

import base64
import hmac
import html
import json
import time
from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from urllib.parse import urlparse

import sentry_sdk
from aiohttp import web

from ..actions.accounts import check_password
from ..db import account_failed, account_get, account_update, user_seen
from ..helpers import is_owner
from ..settings import SETTINGS
from ..store import DATA
from . import devices
from .app import BROKEN
from .core import (
    ACTOR,
    ADMIN,
    DEVICE,
    FRESH,
    HOME,
    OPEN_PATHS,
    OWNER,
    SESSION_COOKIE,
    TOKEN,
    USER,
    form,
    let_us_know,
    respond,
    signature,
)

SEEN: dict[int, float] = {}
SEEN_EVERY = 3600


@web.middleware
async def signed_in(
    request: web.Request,
    handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
) -> web.StreamResponse:
    """Let through only approved people with a valid session, and only forms that
    carry their token."""
    try:
        if (
            request.method == "GET"
            and request.path.endswith("/")
            and request.path != request.app[HOME]
        ):
            raise web.HTTPMovedPermanently(
                request.path.rstrip("/")
                + (f"?{request.query_string}" if request.query_string else "")
            )
        if request.match_info.route.resource is None or any(
            request.path == request.app[HOME].rstrip("/") + p for p in OPEN_PATHS
        ):
            return await handler(request)

        found = devices.read(request)
        if found is None:
            return await login(request)

        uid = found["uid"]
        if found["device"] is None:
            fresh = web.Response()
            moved = await devices.start(
                request, fresh, uid, found["name"], expiry=found["expiry"]
            )
            request[FRESH] = fresh.cookies
            found["device"] = next(
                d for d in DATA.devices.get(uid, []) if d["id"] == moved
            )
        else:
            await devices.seen(uid, found["device"])
        request[DEVICE] = found["device"]
        username, full_name = json.loads(base64.urlsafe_b64decode(found["name"]))
        request[USER] = uid
        request[ACTOR] = SimpleNamespace(id=uid, username=username, full_name=full_name)
        request[OWNER] = is_owner(uid)
        request[ADMIN] = request[OWNER] or uid in DATA.admins
        request[TOKEN] = signature(f"form:{uid}:{found['expiry']}")

        if request.method == "POST":
            sent = (await request.post()).get("csrf", "")
            if not (
                isinstance(sent, str) and hmac.compare_digest(sent, request[TOKEN])
            ):
                raise web.HTTPForbidden(
                    text="This form has expired. Go back and try again."
                )

        if not (request[ADMIN] or uid in DATA.approved):
            asking = request.app[HOME] + "request-access"
            if request.method == "POST" and request.path == asking:
                return await handler(request)
            return respond(
                request,
                "No access",
                "<h1>No access</h1><div class='card'>"
                "<p>You're logged in, but you don't have access at the moment. Ask "
                "for it below, then come back here once it's given.</p>"
                + form(request, asking, "", "Request Access")
                + "</div>",
                403,
            )

        if time.time() - SEEN.get(uid, 0) > SEEN_EVERY:
            SEEN[uid] = time.time()
            await user_seen(uid)
        return await handler(request)
    except (web.HTTPNotFound, web.HTTPMethodNotAllowed):
        return respond(
            request,
            "Page not found",
            f"<div class='hero'>{BROKEN}<h1 data-gone>Page not found</h1><p>There's "
            "nothing at this address. It may have moved, or the link may be wrong.</p>"
            f"<div class='actions'><a class='button' href='{request.app[HOME]}'>Go to "
            "Home</a><button type='button' class='quiet' onclick='history.back()'>Go "
            "Back</button></div>"
            + (
                ""
                if request.get(ADMIN)
                else let_us_know(
                    request,
                    "Expected something here?",
                    "Page not found: "
                    + request.path.removeprefix(request.app[HOME])[:100],
                )
            )
            + "</div>",
            404,
        )
    except (web.HTTPForbidden, web.HTTPBadRequest, web.HTTPConflict) as e:
        if "text/html" not in request.headers.get("Accept", ""):
            raise
        said = e.text or ""
        if said[:3].isdigit():
            said = "You don't have access to that."
        return respond(
            request,
            "Can't do that",
            f"<div class='hero'>{BROKEN}<h1>Can't do that</h1>"
            f"<p>{html.escape(said)}</p>"
            f"<div class='actions'><a class='button' href='{request.app[HOME]}'>Go to "
            "Home</a><button type='button' class='quiet' onclick='history.back()'>Go "
            "Back</button></div></div>",
            e.status,
        )
    except web.HTTPException:
        raise
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return respond(
            request,
            "Something went wrong",
            f"<div class='hero'>{BROKEN}<h1>Something went wrong</h1><p>It's been "
            "logged. Please try again.</p><div class='actions'><button type='button' "
            "onclick='location.reload()'>Try Again</button><a class='button quiet' "
            f"href='{request.app[HOME]}'>Go to Home</a></div></div>",
            500,
        )


async def headers(request: web.Request, response: web.StreamResponse) -> None:
    """Security headers on every response; pages aren't cached."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers.setdefault("Cache-Control", "private, no-store")
    for morsel in (request.get(FRESH) or {}).values():
        response.headers.add("Set-Cookie", morsel.output(header="")[1:])


async def login(request: web.Request) -> web.Response:
    """Log in with an email and password."""
    home = request.app[HOME]
    failed = ""
    email = ""
    if request.method == "POST" and request.path == f"{home}login":
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).netloc != request.host:
            raise web.HTTPForbidden(
                text="This form has expired. Go back and try again."
            )
        sent = await request.post()
        email = str(sent.get("email", "")).strip().lower()[:255]
        account = await account_get(email=email) if email else None
        ok = check_password(
            str(sent.get("password", ""))[:200],
            account["password_hash"] if account and not account["locked"] else None,
        )
        if account and account["locked"]:
            failed = "Too many wrong passwords. Wait 15 minutes and try again."
        elif account and ok and not account["verified"]:
            failed = (
                "Confirm your email first: open the link we sent you."
                f"<form method='post' action='{home}verify'>"
                f"<input type='hidden' name='email' value='{html.escape(email)}'>"
                "<button class='quiet small' type='submit'>Send the Link Again</button></form>"
            )
        elif account and ok:
            await account_update(account["user_id"], failed_logins=0)
            response = web.HTTPFound(home)
            await devices.log_in(request, response, account)
            raise response
        else:
            if account:
                await account_failed(account["user_id"])
            failed = "That email and password don't match."

    return respond(
        request,
        f"{SETTINGS.name} login",
        "<h1>Log in</h1>"
        + (f"<div class='card note'>{failed}</div>" if failed else "")
        + "<div class='card'>"
        + (
            "<div id='finger-box' hidden><button id='finger' type='button' "
            "class='wide'>Log In with Fingerprint</button>"
            "<p id='finger-problem' class='field-error' hidden></p>"
            "<p class='or muted'>or use your password</p></div>"
            if DATA.passkeys
            else ""
        )
        + f"<form method='post' action='{home}login'>"
        "<label>Email<input type='email' name='email' autocomplete='email' "
        f"value='{html.escape(email)}' required></label>"
        "<label>Password<input type='password' name='password' "
        "autocomplete='current-password' required></label>"
        "<button id='password-login' type='submit'>Log In</button></form>"
        f"<p><a href='{home}forgot'>Forgot your password?</a></p>"
        f"<p>New here? <a href='{home}signup'>Create an account</a></p></div>"
        + (
            "<script>(function(){var b=document.getElementById('finger'),"
            "p=document.getElementById('finger-problem');"
            "if(!window.PublicKeyCredential||!PublicKeyCredential."
            "parseRequestOptionsFromJSON)return;"
            "document.getElementById('finger-box').hidden=false;"
            "document.getElementById('password-login').className='quiet';"
            "b.addEventListener('click',function(){p.hidden=true;"
            f"fetch('{home}passkey/login/options',{{method:'POST'}})"
            ".then(function(r){return r.json()}).then(function(o){"
            "return navigator.credentials.get({publicKey:PublicKeyCredential."
            "parseRequestOptionsFromJSON(o)})}).then(function(c){"
            f"return fetch('{home}passkey/login',{{method:'POST',headers:"
            "{'Content-Type':'application/json'},body:JSON.stringify("
            "{credential:c.toJSON()})})}).then(function(r){if(!r.ok)throw 0;"
            "return r.json()}).then(function(d){location.href=d.to})"
            """.catch(function(){p.textContent="Fingerprint login didn't work. """
            """Use your password.";p.hidden=false})})})()</script>"""
            if DATA.passkeys
            else ""
        ),
    )


async def logout(request: web.Request) -> web.Response:
    """Log this device out. It stays on the person's list for next time."""
    device = request.get(DEVICE)
    if device:
        await devices.end(request[USER], device["id"])
    response = web.HTTPFound(request.app[HOME])
    response.del_cookie(SESSION_COOKIE, path=request.app[HOME])
    raise response
