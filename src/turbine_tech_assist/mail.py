"""Sending email through the SMTP account in the settings (a Gmail app password)."""

import asyncio
import html
import logging
import re
import smtplib
from email.message import EmailMessage

import sentry_sdk

from .db import account_get
from .helpers import is_test_mode
from .push import push_to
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
    site = (SETTINGS.website_url or "").rstrip("/")
    blocks = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [x.strip() for x in block.splitlines() if x.strip()]
        link = re.fullmatch(r"(?:(.{1,40}?):\s*)?(https?://\S+)", " ".join(lines))
        if link:
            label = link[1] or "Open"
            blocks.append(
                "<p style='margin:24px 0'><a href='"
                + html.escape(link[2])
                + "' style='display:inline-block;padding:12px 20px;border-radius:10px;"
                "background:#0e7c86;color:#ffffff;font-weight:600;text-decoration:none'>"
                + html.escape(label)
                + "</a></p>"
            )
            continue
        if all(x.startswith("• ") for x in lines):
            blocks.append(
                "<ul style='margin:0 0 16px;padding-left:20px'>"
                + "".join(
                    f"<li style='margin:4px 0'>{html.escape(x[2:])}</li>" for x in lines
                )
                + "</ul>"
            )
            continue
        parts = []
        for x in lines:
            label = re.fullmatch(r"([A-Z][\w ]{0,24}):(?:\s+(.+))?", x)
            parts.append(
                f"<strong>{html.escape(label[1])}:</strong>"
                + (f" {html.escape(label[2])}" if label[2] else "")
                if label
                else re.sub(
                    r"https?://[^\s<\"']+",
                    lambda m: f"<a href='{m[0]}' style='color:#0e7c86'>{m[0]}</a>",
                    html.escape(x, quote=False),
                )
            )
        blocks.append(f"<p style='margin:0 0 16px'>{'<br>'.join(parts)}</p>")
    heading = subject.removeprefix(f"{SETTINGS.name}: ")
    message.add_alternative(
        "<!doctype html><html><body style='margin:0;padding:24px 12px;"
        "background:#f1f4f7;font-family:Inter,-apple-system,Segoe UI,Roboto,sans-serif;"
        "color:#16202c;font-size:15px;line-height:1.55'>"
        "<table role='presentation' width='100%' cellspacing='0' cellpadding='0'>"
        "<tr><td align='center'><table role='presentation' width='100%' "
        "cellspacing='0' cellpadding='0' style='max-width:560px'>"
        "<tr><td style='padding:0 4px 16px'>"
        + (
            f"<img src='{html.escape(site)}/icon-192.png' width='32' height='32' "
            "alt='' style='vertical-align:middle;border-radius:8px;margin-right:10px'>"
            if site
            else ""
        )
        + f"<span style='vertical-align:middle;font-weight:700;font-size:17px'>"
        f"{html.escape(SETTINGS.name)}</span></td></tr>"
        "<tr><td style='background:#ffffff;border-radius:14px;padding:28px 28px 12px'>"
        f"<h1 style='margin:0 0 18px;font-size:20px;line-height:1.3'>"
        f"{html.escape(heading)}</h1>"
        + "".join(blocks)
        + "</td></tr><tr><td style='padding:16px 4px;color:#6b7785;font-size:13px'>"
        f"Sent by {html.escape(SETTINGS.name)}</td></tr></table></td></tr></table></body></html>",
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
    except smtplib.SMTPAuthenticationError as e:
        sentry_sdk.capture_exception(e)
        return False
    except OSError as e:
        logging.warning("Turbine Tech Assist email didn't send: %r", e)
        return False
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return False


async def email_alert(text: str, path: str = "", user_id: int | None = None) -> bool:
    """Email a plain-text alert, whose first line is the subject, to one person
    (user_id) about their own account. Without user_id it's for the owner
    about something waiting on the Admin page: that goes to their phones, not
    by email. Returns whether an email was sent."""
    try:
        if not user_id:
            if SETTINGS.owner_id:
                await push_to(None, [int(SETTINGS.owner_id)], text, path or "admin")
            return False
        account = await account_get(user_id=user_id)
        if not (account and account["verified"]):
            return False
        first, _, rest = text.strip().partition("\n")
        subject = re.sub(r"^\W+", "", first).strip() or SETTINGS.name
        site = (SETTINGS.website_url or "").rstrip("/")
        return await send_email(
            account["email"],
            subject,
            (rest.strip() or subject)
            + (
                f"\n\n{'Open it' if path else 'Open the website'}: {site}/{path}"
                if site
                else ""
            ),
        )
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return False
