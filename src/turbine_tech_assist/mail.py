"""Sending email through the SMTP account in the settings (a Gmail app password)."""

import asyncio
import html
import re
import smtplib
from email.message import EmailMessage

import sentry_sdk

from .db import account_get, email_choices, setting_save, users_get
from .helpers import is_owner, is_test_mode
from .news import LATEST, NEWS
from .settings import SETTINGS
from .store import DATA

STAFF_EMAILS = frozenset({"added", "edited", "deleted"})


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
    message.add_alternative(
        "<div style='font-family: sans-serif; font-size: 15px; line-height: 1.5'>"
        + re.sub(
            r"https?://[^\s<\"']+",
            lambda m: f'<a href="{m.group(0)}">{m.group(0)}</a>',
            html.escape(text, quote=False),
        ).replace("\n", "<br>")
        + "</div>",
        subtype="html",
    )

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
    """Email a plain-text alert, whose first line is the subject: to one person
    (user_id), or
    to everyone whose email choices include that verb (added, edited or deleted;
    the owner and admins get them unless they've turned them off), or with no
    verb to the owner and, unless owner_only, the admins. The owner also gets the
    Undo link. Returns how many were sent."""
    try:
        if user_id is not None:
            people = [user_id]
        else:
            chosen = await email_choices() if verb else {}
            people = [
                int(r["user_id"])
                for r in await users_get()
                if int(r["user_id"]) != skip
                and (is_owner(r["user_id"]) or not owner_only)
                and (
                    verb
                    in chosen.get(
                        int(r["user_id"]),
                        STAFF_EMAILS
                        if is_owner(r["user_id"]) or r.get("is_admin")
                        else set(),
                    )
                    if verb
                    else is_owner(r["user_id"]) or bool(r.get("is_admin"))
                )
            ]
        first, _, rest = text.strip().partition("\n")
        subject = re.sub(r"^\W+", "", first).strip() or SETTINGS.name
        site = (SETTINGS.website_url or "").rstrip("/")
        sent = 0
        for person in people:
            account = await account_get(user_id=person)
            if not (account and account["verified"]):
                continue
            body = (rest.strip() or subject) + (
                f"\n\n{'Open it' if path else 'Open the website'}: {site}/{path}"
                if site
                else ""
            )
            if undo and site and is_owner(person):
                body += f"\n\nUndo this change: {site}/undo/{undo}"
            sent += await send_email(account["email"], subject, body)
        return sent
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return 0


async def email_news() -> int:
    """Email the newest release's news, once, to people who asked for it."""
    try:
        if DATA.news_sent == LATEST:
            return 0
        DATA.news_sent = LATEST
        await setting_save("news_sent", LATEST)
        text = "\n".join(f"• {line}" for line in NEWS[LATEST])
        site = (SETTINGS.website_url or "").rstrip("/")
        sent = 0
        for person, kinds in (await email_choices()).items():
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
