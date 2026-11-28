"""Logging in to the website in tests, and reading its forms."""

import hashlib
import hmac
import re
import time

TOKEN = "123456:test-token"
APPROVED = 1111
STRANGER = 2222


def login_query(user_id=APPROVED, auth_date=None, token=TOKEN, **extra):
    params = {
        "id": str(user_id),
        "first_name": "Sam",
        "auth_date": str(int(auth_date or time.time())),
        **extra,
    }
    check = "\n".join(f"{k}={params[k]}" for k in sorted(params))
    params["hash"] = hmac.new(
        hashlib.sha256(token.encode()).digest(), check.encode(), hashlib.sha256
    ).hexdigest()
    return params


async def signed_in(client, user_id=APPROVED):
    r = await client.get(
        "/turbine-tech-assist/login",
        params=login_query(user_id),
        allow_redirects=False,
    )
    assert r.status == 302
    cookie = r.cookies["turbine_tech_assist_session"]
    client.session.cookie_jar.clear()
    return {"Cookie": f"turbine_tech_assist_session={cookie.value}"}


async def form_token(client, headers):
    """The anti-forgery token the website puts in its forms."""
    text = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
    return re.search(r"name='csrf' value='([0-9a-f]+)'", text).group(1)
