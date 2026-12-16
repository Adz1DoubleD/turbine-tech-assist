"""Phone notifications: the site's own notifications, also pushed to the phones
people have allowed them on. They're web push messages signed with the PUSH_KEY
setting (a VAPID private key); without it nothing is pushed and the site
doesn't offer it. Each person's switches decide what reaches their phone, just
as they decide what shows on the site."""

import asyncio
import base64
import json
import logging
from functools import cache
from typing import Any

import aiohttp
import sentry_sdk
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02
from pywebpush import WebPushException, webpush_async

from .db import push_drop, push_people, push_targets
from .settings import SETTINGS


@cache
def public_key(private: str | None) -> str:
    """The key a phone needs to sign up for notifications, from the PUSH_KEY
    setting (private), or "" without one."""
    if not private:
        return ""
    point = Vapid02.from_string(private).public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return base64.urlsafe_b64encode(point).rstrip(b"=").decode()


async def send(people: list[dict[str, Any]], text: str, url: str, tag: str) -> None:
    """Push one notification to each of these people's phones. The first line
    of text is its title and the rest its body; url is the page a tap opens,
    under home; tag stops repeats piling up. Phones that have gone are
    forgotten."""
    if not SETTINGS.push_key or not people:
        return
    title, _, rest = text.strip().partition("\n")
    body = " ".join(line.strip() for line in rest.splitlines() if line.strip())
    data = json.dumps(
        {"title": title, "body": body[:160], "url": url, "tag": tag},
        ensure_ascii=False,
    )
    sender = SETTINGS.smtp_from or SETTINGS.owner_email or "noreply@example.com"

    async def one(phone: dict[str, Any]) -> None:
        try:
            await webpush_async(
                phone,
                data,
                vapid_private_key=SETTINGS.push_key,
                vapid_claims={"sub": f"mailto:{sender}"},
                ttl=86400,
                timeout=10,
            )
        except WebPushException as e:
            status = e.response.status if e.response is not None else 0
            if status in (404, 410):
                await push_drop(phone.get("endpoint", ""))
            elif status == 429 or status >= 500:
                logging.warning(
                    "Turbine Tech Assist push service failed: HTTP %s", status
                )
            else:
                sentry_sdk.capture_exception(e)
        except (aiohttp.ClientError, TimeoutError) as e:
            logging.warning("Turbine Tech Assist push service didn't answer: %r", e)
        except Exception as e:
            sentry_sdk.capture_exception(e)

    await asyncio.gather(
        *(one(phone) for p in people for phone in json.loads(p["push"] or "[]"))
    )


async def push_note(note_id: int) -> None:
    """Push a site notification to the phones of everyone who'll see it. A tap
    opens it through open/<id>, which also marks it seen on the site."""
    if not SETTINGS.push_key or not note_id:
        return
    try:
        people = await push_targets(note_id)
        if people:
            text = people[0]["text"].split("\n\nWas:\n")[0]
            await send(people, text, f"open/{note_id}", f"n{note_id}")
    except Exception as e:
        sentry_sdk.capture_exception(e)


def new_key() -> str:
    """A fresh private key for the PUSH_KEY setting."""
    vapid = Vapid02()
    vapid.generate_keys()
    number = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    return base64.urlsafe_b64encode(number).rstrip(b"=").decode()


async def push_to(key: str | None, user_ids: list[int], text: str, url: str) -> None:
    """Push to these people's phones: feedback replies when their replies
    switch (key) is on, or the owner's requests (key None, always)."""
    if not SETTINGS.push_key:
        return
    try:
        await send(await push_people(key, user_ids), text, url, f"{key}:{url}")
    except Exception as e:
        sentry_sdk.capture_exception(e)
