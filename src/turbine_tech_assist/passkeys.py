"""Fingerprint login: each device can keep its own passkey, so people log in
with a fingerprint or face instead of typing their password."""

import json
import os
import time
from urllib.parse import urlparse

import sentry_sdk
import webauthn
from aiohttp import web
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from . import devices
from .actions import local_now
from .core import DEVICE, HOME, USER
from .db import account_get
from .settings import SETTINGS
from .store import DATA

CHALLENGES: dict[str, float] = {}
MAX_CHALLENGES = 1000


def site(request: web.Request) -> tuple[str, str]:
    address = urlparse(SETTINGS.website_url or "")
    if address.hostname:
        return address.hostname, f"{address.scheme}://{address.netloc}"
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    return request.host.split(":")[0], f"{proto}://{request.host}"


def challenge() -> bytes:
    made = os.urandom(32)
    now = time.time()
    for old in [c for c, t in CHALLENGES.items() if t < now]:
        CHALLENGES.pop(old)
    while len(CHALLENGES) >= MAX_CHALLENGES:
        CHALLENGES.pop(next(iter(CHALLENGES)))
    CHALLENGES[bytes_to_base64url(made)] = now + 300
    return made


def challenge_used(sent: dict) -> bytes | None:
    try:
        client = json.loads(
            base64url_to_bytes(sent["response"]["clientDataJSON"]).decode()
        )
        if CHALLENGES.pop(client["challenge"], 0) > time.time():
            return base64url_to_bytes(client["challenge"])
    except Exception:
        return None
    return None


async def login_options(request: web.Request) -> web.Response:
    rp_id, _ = site(request)
    return web.Response(
        text=webauthn.options_to_json(
            webauthn.generate_authentication_options(
                rp_id=rp_id,
                challenge=challenge(),
                user_verification=UserVerificationRequirement.REQUIRED,
            )
        ),
        content_type="application/json",
    )


async def login(request: web.Request) -> web.Response:
    """Log in with a passkey. The key says whose it is, so no email is needed."""
    rp_id, origin = site(request)
    try:
        credential = (await request.json()).get("credential") or {}
        expected = challenge_used(credential)
        uid = int(
            base64url_to_bytes(credential["response"]["userHandle"]).decode() or 0
        )
        keys = DATA.passkeys.get(uid, [])
        stored = next(k for k in keys if k["id"] == credential.get("id"))
        account = await account_get(user_id=uid)
        if not expected or not account or account["locked"]:
            raise ValueError("unknown passkey, challenge or account")
        checked = webauthn.verify_authentication_response(
            credential=credential,
            expected_challenge=expected,
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=base64url_to_bytes(stored["key"]),
            credential_current_sign_count=stored.get("count", 0),
            require_user_verification=True,
        )
    except Exception:
        raise web.HTTPForbidden() from None
    await devices.save_keys(
        uid,
        [{**k, "count": checked.new_sign_count} if k is stored else k for k in keys],
    )
    response = web.json_response({"to": request.app[HOME]})
    await devices.log_in(request, response, account, stored.get("device", ""))
    return response


async def register_options(request: web.Request) -> web.Response:
    rp_id, _ = site(request)
    uid = request[USER]
    return web.Response(
        text=webauthn.options_to_json(
            webauthn.generate_registration_options(
                rp_id=rp_id,
                rp_name=SETTINGS.name,
                user_name=DATA.names.get(uid, SETTINGS.name),
                user_id=str(uid).encode(),
                challenge=challenge(),
                authenticator_selection=AuthenticatorSelectionCriteria(
                    resident_key=ResidentKeyRequirement.REQUIRED,
                    user_verification=UserVerificationRequirement.REQUIRED,
                ),
                exclude_credentials=[
                    PublicKeyCredentialDescriptor(id=base64url_to_bytes(k["id"]))
                    for k in DATA.passkeys.get(uid, [])
                ],
            )
        ),
        content_type="application/json",
    )


async def register(request: web.Request) -> web.Response:
    """Keep the passkey this device just made, tied to this device."""
    uid = request[USER]
    rp_id, origin = site(request)
    try:
        credential = json.loads(str((await request.post()).get("credential", "")))
        expected = challenge_used(credential)
        if not expected:
            raise ValueError("unknown challenge")
        made = webauthn.verify_registration_response(
            credential=credential,
            expected_challenge=expected,
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=True,
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)
        raise web.HTTPBadRequest(
            text="Fingerprint or Face ID didn't turn on."
        ) from None
    made_id = bytes_to_base64url(made.credential_id)
    device = (request.get(DEVICE) or {}).get("id", "")
    await devices.save_keys(
        uid,
        [
            *(k for k in DATA.passkeys.get(uid, []) if k.get("device") != device),
            {
                "device": device,
                "id": made_id,
                "key": bytes_to_base64url(made.credential_public_key),
                "count": made.sign_count,
                "added": local_now().date().isoformat(),
            },
        ],
    )
    return web.json_response({"id": made_id})


async def remove(request: web.Request) -> web.Response:
    """Turn fingerprint login off on this device."""
    uid = request[USER]
    device = (request.get(DEVICE) or {}).get("id", "")
    await devices.save_keys(
        uid, [k for k in DATA.passkeys.get(uid, []) if k.get("device") != device]
    )
    return web.json_response({"ok": True})
