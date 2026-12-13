"""Logging in to the website in tests, and reading its forms."""

import base64
import json
import re
import time

TOKEN = "123456:test-token"
APPROVED = 1111
STRANGER = 2222


async def signed_in(client, user_id=APPROVED, name="Sam"):
    """A session cookie like the one a good login sets."""
    from turbine_tech_assist.store import DATA
    from turbine_tech_assist.web.core import signature

    DATA.names.setdefault(user_id, name)
    who = base64.urlsafe_b64encode(json.dumps([None, name]).encode()).decode()
    value = f"{user_id}.{int(time.time()) + 3600}.{who}"
    client.session.cookie_jar.clear()
    return {"Cookie": f"turbine_tech_assist_session={value}.{signature(value)}"}


async def form_token(client, headers):
    """The anti-forgery token the website puts in its forms."""
    text = await (
        await client.get("/turbine-tech-assist/profile", headers=headers)
    ).text()
    return re.search(r"name='csrf' value='([0-9a-f]+)'", text).group(1)
