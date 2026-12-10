"""Sending email through the SMTP account in the settings (a Gmail app password)."""

import asyncio
import re
import smtplib
from email.message import EmailMessage

import sentry_sdk

from .db import account_get, email_muted, news_mark_sent, users_get
from .helpers import is_owner, is_test_mode
from .news import LATEST, NEWS
from .settings import SETTINGS


async def send_email(to: str, subject: str, text: str) -> bool:
    if is_test_mode() or not (SETTINGS.smtp_user and SETTINGS.smtp_password):
        if is_test_mode():
            print(f"📧 [test] Email to {to}: {subject}\n{text}", flush=True)
            return True
        return False
    message = EmailMessage()
    message["From"] = f"{SETTINGS.name} <{SETTINGS.smtp_from or SETTINGS.smtp_user}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)

    def send() -> None:
        s = smtplib.SMTP(SETTINGS.smtp_host, int(SETTINGS.smtp_port), timeout=20)
        try:
            s.starttls()
            s.login(SETTINGS.smtp_user, SETTINGS.smtp_password)
            s.send_message(message)
        finally:
            s.close()

    try:
        await asyncio.to_thread(send)
        return True
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return False


async def email_alert(
    text: str,
    path: str = "",
    owner_only: bool = False,
    user_id: int | None = None,
    skip: int | None = None,
    undo: str | None = None,
    verb: str | None = None,
) -> int:
    """Email an alert written in Markdown (*bold*, `code`): to one person (user_id), or
    to the owner and admins who have email logins, leaving out anyone who has
    turned off emails for that verb (added, edited or deleted), plus users who
    turned them on. The owner also gets the Undo link. Returns how many were
    sent."""
    try:
        if user_id is not None:
            people = [user_id]
        else:
            muted = await email_muted() if verb else {}
            wanted = (
                await email_muted("email_wanted") if verb and not owner_only else {}
            )
            people = [
                int(r["user_id"])
                for r in await users_get()
                if (
                    (is_owner(r["user_id"]) or (r.get("is_admin") and not owner_only))
                    and verb not in muted.get(int(r["user_id"]), set())
                    or not (is_owner(r["user_id"]) or r.get("is_admin"))
                    and verb in wanted.get(int(r["user_id"]), set())
                )
                and int(r["user_id"]) != skip
            ]
        plain = re.sub(r"\\(.)", r"\1", re.sub(r"[*`]", "", text)).strip()
        site = (SETTINGS.website_url or "").rstrip("/")
        sent = 0
        for person in people:
            account = await account_get(user_id=person)
            if not (account and account["verified"]):
                continue
            body = plain + (f"\n\nOpen the website: {site}/{path}" if site else "")
            if undo and site and is_owner(person):
                body += f"\n\nUndo this change: {site}/undo/{undo}"
            subject = re.sub(r"^\W+", "", plain.splitlines()[0]) or SETTINGS.name
            sent += await send_email(account["email"], subject, body)
        return sent
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return 0


async def email_news() -> int:
    """Email the newest release's news, once, to people who asked for it."""
    try:
        if not await news_mark_sent(LATEST):
            return 0
        text = "\n".join(f"• {line}" for line in NEWS[LATEST])
        site = (SETTINGS.website_url or "").rstrip("/")
        sent = 0
        for person, kinds in (await email_muted("email_wanted")).items():
            account = await account_get(user_id=person)
            if "news" in kinds and account and account["verified"]:
                sent += await send_email(
                    account["email"],
                    f"What's new in {SETTINGS.name}",
                    f"What's new:\n\n{text}"
                    + (f"\n\nOpen the website: {site}/" if site else "")
                    + "\n\nTurn these emails off in Settings.",
                )
        return sent
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return 0
